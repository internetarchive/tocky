from collections.abc import Iterable, Iterator
import functools
from io import BytesIO
import itertools
import json
import re
import sys
from typing import Any, Literal, NotRequired, TypedDict, cast
import httpx
from internetarchive import get_session
from PIL import Image
from lxml import etree
import pycountry
from requests import HTTPError
import concurrent.futures
from dataclasses import dataclass
from dotenv import load_dotenv
import requests

from tocky.env import get_env
from tocky.utils import PageScan

load_dotenv()  # take environment variables from .env.

env = get_env()
ia_session = get_session()

class IaMetadata(TypedDict):
  identifier: str
  ppi: str
  language: NotRequired[str | list[str]]
  """Usually 3 letter MARC code"""
  ocr_detected_lang: NotRequired[str]
  """ISO 639-1 code, eg 'en'"""
  title: str
  imagecount: str

class IaFileMetadata(TypedDict):
  name: str
  source: Literal['derivative', 'original', 'metadata']
  format: str
  mtime: str
  size: str
  md5: str
  filecount: str


class IaFullMetadata(TypedDict):
  metadata: IaMetadata
  files: list[IaFileMetadata]
  server: str
  """The datanode the item is on, e.g. 'ia800602.us.archive.org'"""
  dir: str
  """The item's path on that server, e.g. '/2/items/goody'"""
  d1: NotRequired[str]
  """The item's primary datanode"""
  d2: NotRequired[str]
  """The item's backup datanode"""

def get_ia_metadata_field(ocaid: str, path: str) -> Any:
  return ia_session.get(f"https://archive.org/metadata/{ocaid}/{path.lstrip('/')}").json()['result']

@functools.cache
def get_ia_metadata(ocaid: str, path: str | None = None) -> IaFullMetadata:
  return ia_session.get(f"https://archive.org/metadata/{ocaid}").json()

def get_page_image(
  ocaid: str,
  leaf_num: int,
  ext='jpg',
  reduce=2,
  quality=80,
  jp2_zip=None,
  stream=False,
) -> Image.Image:
  jp2_zip = jp2_zip or f"{ocaid}_jp2.zip"
  file_prefix = jp2_zip.replace('_jp2.zip', '')
  url = f"https://archive.org/download/{ocaid}/{jp2_zip}/{jp2_zip.replace('.zip', '')}%2F{file_prefix}_{leaf_num:04}.jp2"
  img = ia_session.get(
    url,
    params={
      'ext': ext,
      'reduce': str(reduce),
      'quality': str(quality),
    },
    stream=stream
  )

  if stream:
    return img  # TODO: Fix type

  img.raise_for_status()

  return Image.open(BytesIO(img.content))

def get_page_scan(
  ocaid: str,
  leaf_num: int,
  ext = 'jpg',
  reduce = 0,
  quality = 100,
  image: Image.Image | None = None
) -> PageScan:
  """
  :param ocaid: The identifier of the item on archive.org
  :param leaf_num: The leaf number of the page to fetch
  :param image: An optional PIL Image object to use instead of fetching the image from the internet
  """
  full_metadata = get_ia_metadata(ocaid)

  if not image:
    jp2_zip = get_main_jp2_zip(full_metadata)
    image = get_page_image(ocaid, leaf_num, ext=ext, reduce=reduce, quality=quality, jp2_zip=jp2_zip)

  return PageScan(
    uri=f'https://archive.org/details/{ocaid}#page/leaf{leaf_num}',
    image=image,
    dpi=int(full_metadata['metadata'].get('ppi') or get_ppi_from_djvu_xml(ocaid)),
    lang=get_ia_language(full_metadata['metadata']),
  )


def get_ia_language(metadata: IaMetadata) -> str:
  """
  The item's language as an ISO 639-2 code. Not every item has a `language`; fall
  back to the language the OCR detected, then to English.
  """
  for field in ('language', 'ocr_detected_lang'):
    value = metadata.get(field)
    if isinstance(value, list):
      value = value[0] if value else None
    if value and (code := ia_language_to_iso639_2_code(value)):
      return code
  return 'eng'


def get_main_jp2_zip(ocaid_or_metadata: str | IaFullMetadata) -> str:
  if isinstance(ocaid_or_metadata, str):
    full_metadata = get_ia_metadata(ocaid_or_metadata)
  else:
    full_metadata = ocaid_or_metadata

  all_jp2_zips = list(
    file
    for file in full_metadata['files']
    if file['name'].endswith('_jp2.zip') and not file['name'].endswith('_raw_jp2.zip')
  )
  assert all_jp2_zips, "No jp2 files found"
  assert len(all_jp2_zips) == 1, f"Multiple jp2 files found {[f['name'] for f in all_jp2_zips]}"
  jp2_zip = all_jp2_zips[0]
  return jp2_zip['name']


def get_book_images(
  ocaid: str,
  leaf_nums: Iterable[int],
  reduce = 3,
) -> Iterator[Image.Image]:
  jp2_zip = get_main_jp2_zip(ocaid)
  def get_image(leaf_num: int):
    # try:
      return get_page_image(ocaid, leaf_num, reduce=reduce, jp2_zip=jp2_zip)
    # except HTTPError as e:
    #   # Return an empty image of size 100x300
    #   return Image.new('RGB', (100, 300))
    
  with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
    return executor.map(get_image, leaf_nums)

def ia_language_to_iso639_2_code(lang: str) -> str | None:
  if len(lang) == 3:
    return lang
  elif len(lang) == 2:
    language = pycountry.languages.get(alpha_2=lang)
    return language.alpha_3 if language else None
  else:
    language = pycountry.languages.get(name=lang)
    if language:
      return language.alpha_3
    else:
      return None

def extract_leaf_num(page_filename: str) -> int:
  """
  E.g. 'goody_0001.djvu' -> 1
  """
  m = re.search(r'(?:_)(\d+)(?:\.djvu)', page_filename)
  if not m:
    raise ValueError(f"Unable to extract leaf number from {page_filename}")
  return int(m.group(1))

def ocaid_to_djvu_url(ocaid: str) -> str:
  get_ia_metadata(ocaid)
  return f"https://archive.org/download/{ocaid}/{ocaid}_djvu.xml"

def get_djvu_pages(djvu_url: str, start: int=0, end: int=sys.maxsize):
    response = ia_session.get(djvu_url, stream=True)

    if response.status_code != 200:
        print("Error: Unable to fetch the DJVU file.")
        return

    response.raw.decode_content = True
    for _, elem in itertools.islice(etree.iterparse(response.raw, events=("end",), tag="OBJECT"), start, end):
      page_name = cast(str, elem.xpath(".//PARAM[@name='PAGE']/@value")[0])
      yield page_name, cast(etree._Element, elem)


@env.cache.memoize(expire=60 * 60)
def get_ppi_from_djvu_xml(ocaid: str) -> int:
  """
  Fetches the PPI from the DJVU XML file of an item on archive.org
  """
  djvu_url = ocaid_to_djvu_url(ocaid)
  for _, elem in itertools.islice(get_djvu_pages(djvu_url), 10):
    if ppi_value := cast(list[str] | None, elem.xpath(".//PARAM[@name='DPI']/@value")):
      return int(ppi_value[0])
  raise ValueError(f"No DPI found in DJVU XML for {ocaid}")


def get_djvu_by_leaf_nums(djvu_url: str, start: int, end: int):
  """
  Fetches the Djvu XML for a range of leaf numbers, inclusive
  """

  for page_name, elem in get_djvu_pages(djvu_url):
    leaf_num = extract_leaf_num(page_name)
    if start <= leaf_num <= end:
      yield leaf_num, elem
    if leaf_num > end:
      break

@dataclass
class OcrPage:
  index: int
  """Index of the page in the item's OCR (djvu XML)"""
  leaf_num: int
  page_type: str | None = None
  """From the scandata, e.g. 'Cover', 'Title', 'Normal'"""


def get_ocr_pages(ocaid: str) -> list[OcrPage]:
  """
  The pages that are in the item's OCR, in order. These are the scandata pages with
  `addToAccessFormats` set; the djvu XML has one page per such leaf. Items without a
  scandata file are assumed to have one OCR page per image.
  """
  metadata = get_ia_metadata(ocaid)
  scandata_name = f'{ocaid}_scandata.xml'
  if any(f['name'] == scandata_name for f in metadata['files']):
    resp = ia_session.get(f'https://archive.org/download/{ocaid}/{scandata_name}')
    resp.raise_for_status()
    root = etree.fromstring(resp.content)
    leaves = [
      (int(page.get('leafNum')), page.findtext('pageType'))
      for page in root.iterfind('.//page')
      if (page.findtext('addToAccessFormats') or 'true').strip() == 'true'
    ]
    return [OcrPage(i, leaf_num, page_type) for i, (leaf_num, page_type) in enumerate(leaves)]

  return [OcrPage(i, i) for i in range(int(metadata['metadata']['imagecount']))]


def get_djvu_page_at_index(ocaid: str, index: int) -> str | None:
  """
  Fetch the djvu XML of a single OCR page, without downloading the item's whole djvu
  XML. Returns None if the index is past the end of the OCR.
  """
  metadata = get_ia_metadata(ocaid)
  # The metadata is cached for the process's lifetime, so its server may since have gone down
  servers = [s for s in dict.fromkeys([metadata['server'], metadata.get('d1'), metadata.get('d2')]) if s]
  for i, server in enumerate(servers):
    try:
      resp = ia_session.get(
        f"https://{server}/BookReader/BookReaderGetTextWrapper.php",
        params={
          'path': f"{metadata['dir']}/{ocaid}_djvu.xml",
          'mode': 'djvu_xml',
          'page': index,
        },
      )
      resp.raise_for_status()
      break
    except requests.RequestException:
      if i == len(servers) - 1:
        raise
  # Drop the XML declaration: lxml refuses str input that declares an encoding
  return re.sub(r'^\s*<\?xml[^>]*\?>\s*', '', resp.text) or None


class IaLiteMetadata(TypedDict):
  identifier: str
  openlibrary_edition: str | None

def bulk_ia_to_ol(ia_records: list[IaLiteMetadata]) -> dict[str, dict]:
  ol_records_by_key = requests.get('http://openlibrary.org/api/get_many', params={
    'keys': json.dumps([
      f'/books/{metadata["openlibrary_edition"]}'
      for metadata in ia_records
    ])
  }).json()['result']
    
  for ia_record in ia_records:
    ol_record = ol_records_by_key[f'/books/{ia_record["openlibrary_edition"]}']
    if 'ocaid' not in ol_record:
      ol_record['ocaid'] = ia_record['identifier']
  
  return ol_records_by_key


async def ia_advanced_search_at_index(
  q: str,
  index: int,
  fl: str | None = None,
  sort: str | None = None,
  buffer_size: int = 100,
):
  page = (index // buffer_size) + 1
  index_in_page = index % buffer_size
  result = await ia_advanced_search(
    q=q,
    fl=fl,
    rows=buffer_size,
    page=page,
    sort=sort,
  )
  # Now swap out docs to be just the desired index
  docs = result['response']['docs']
  if index_in_page >= len(docs):
    docs = []
  else:
    docs = [docs[index_in_page]]
  
  return {
    'responseHeader': {
      **result['responseHeader'],
      'params': {
        **result['responseHeader'].get('params', {}),
        'rows': 1,
        'page': index,
      },
    },
    'response': {
      'start': index,
      'docs': docs,
    },
  }


@env.cache.amemoize(expire=60 * 60)
async def ia_advanced_search(
  q: str,
  fl: str | None = None,
  rows: int = 100,
  page: int = 1,
  sort: str | None = None,
):
  async with httpx.AsyncClient() as client:
      resp = await client.get('https://archive.org/advancedsearch.php', params={
          'q': q,
          **({'fl': fl} if fl else {}),
          'rows': rows,
          'page': page,
          **({'sort': sort} if sort else {}),
          'output': 'json',
      })
      print(f"IA advanced search: {resp.url}")
      resp.raise_for_status()
      return resp.json()
