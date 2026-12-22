"""
Description extraction: find the publisher's description (blurb) of a book, and any
printed review quotes, in the OCR of the pages near its covers.
"""
import concurrent.futures
from dataclasses import dataclass, field
import json
import re
from typing import Literal

from tocky.jobs.queue import push_to_toc_queue, update_toc_queue
from tocky.ocr.printer import print_ocr
from tocky.utils import ResultStat, get_tocky_version, run_with_result_stats
from tocky.utils.expense_tracker import DatabaseExpenseTracker
from tocky.utils.ia import OcrPage, get_djvu_page_at_index, get_ocr_pages, get_page_scan
from tocky.utils.llm import hit_llm
from tocky.utils.models import LLMSpecifier, get_model_info
from tocky.utils.phase import AbstractPhase


SYSTEM_PROMPT = """
You read the OCR text of the first and last pages of a scanned book (covers, flaps, front matter, back matter).

Return only JSON: {"description": string | null, "description_leafs": [leaf numbers], "reviews": [{"quote": string, "attribution": string | null}], "author_bios": [{"name": string | null, "bio": string, "leafs": [leaf numbers]}]}

- description: the publisher's blurb describing the book, as printed (typically on the back cover or an inside flap). Copy it verbatim, fixing only obvious OCR errors and hyphenation across line breaks; join lines into normal paragraphs separated by a blank line. Do not include review quotes, author bios, prices, ISBNs or barcodes in it. null if there is no such blurb.
- description_leafs: the leaf numbers of the pages the description was taken from.
- reviews: printed praise of the book or author, e.g. "Riveting!" -Stephen King. Copy the quote verbatim; attribution is the person and/or publication as printed.
- author_bios: each "About the author" text (typically on the back flap, back cover or last pages), one entry per person, e.g. the author and the illustrator or translator. name is the person it describes. Copy bio verbatim like the description, including the name when the text starts with it, and don't include photo credits. Empty if there are none.
- Never invent text that isn't in the OCR.
""".strip()


@dataclass
class DescriptionExtractorOptions:
  model: LLMSpecifier | str = 'openai/gpt-6-luna'
  first_pages: int = 10
  """How many pages to read from the start of the book"""
  last_pages: int = 4
  """How many pages to read from the end of the book"""
  redo_ocr: bool = False
  ocr_engine: Literal['easyocr', 'tesseract', 'azure'] = 'azure'


@dataclass
class Review:
  quote: str
  attribution: str | None = None


@dataclass
class AuthorBio:
  bio: str
  name: str | None = None
  leafs: list[int] = field(default_factory=list)


@dataclass
class DescriptionResult:
  description: str | None
  description_leafs: list[int] = field(default_factory=list)
  reviews: list[Review] = field(default_factory=list)
  author_bios: list[AuthorBio] = field(default_factory=list)
  prompt_tokens: int = 0
  completion_tokens: int = 0

  def to_dict(self) -> dict:
    return {
      'description': self.description,
      'description_leafs': self.description_leafs,
      'reviews': [review.__dict__ for review in self.reviews],
      'author_bios': [author_bio.__dict__ for author_bio in self.author_bios],
      'prompt_tokens': self.prompt_tokens,
      'completion_tokens': self.completion_tokens,
    }


class DescriptionExtractor(AbstractPhase[DescriptionExtractorOptions]):
  name = 'description_extractor'

  pages: list[OcrPage] | None = None
  raw_ocr: list[str] | None = None

  def __init__(self):
    super().__init__()
    self.P = DescriptionExtractorOptions()

  def select_pages(self, ocaid: str) -> list[OcrPage]:
    ocr_pages = get_ocr_pages(ocaid)
    if len(ocr_pages) <= self.P.first_pages + self.P.last_pages:
      return ocr_pages
    return ocr_pages[:self.P.first_pages] + ocr_pages[len(ocr_pages) - self.P.last_pages:]

  def fetch_ocr(self, ocaid: str, page: OcrPage) -> str:
    if self.P.redo_ocr:
      from tocky.ocr import ocr_djvu_page
      return ocr_djvu_page(get_page_scan(ocaid, page.leaf_num), engine=self.P.ocr_engine)
    return get_djvu_page_at_index(ocaid, page.index) or ''

  def extract(self, ocaid: str) -> DescriptionResult:
    self.pages = self.select_pages(ocaid)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
      self.raw_ocr = list(executor.map(lambda page: self.fetch_ocr(ocaid, page), self.pages))

    ocr_text = '\n\n'.join(
      f'=== LEAF {page.leaf_num}{f" ({page.page_type})" if page.page_type else ""} ===\n'
      + (print_ocr(raw) if raw else '')
      for page, raw in zip(self.pages, self.raw_ocr)
    )

    model = get_model_info(self.P.model)
    assert model, f"Model {self.P.model} not found"
    completion = self.log_llm_expense(model, hit_llm)(
      self.P.model,
      messages=[{'role': 'user', 'content': ocr_text}],
      system_prompt=SYSTEM_PROMPT,
    )
    content = completion.choices[0].message.content
    assert content and completion.usage

    parsed = parse_json_response(content)
    return DescriptionResult(
      description=parsed.get('description') or None,
      description_leafs=[int(leaf) for leaf in parsed.get('description_leafs') or []],
      reviews=[
        Review(quote=review['quote'], attribution=review.get('attribution'))
        for review in parsed.get('reviews') or []
        if review.get('quote')
      ],
      author_bios=[
        AuthorBio(
          bio=author_bio['bio'],
          name=author_bio.get('name') or None,
          leafs=[int(leaf) for leaf in author_bio.get('leafs') or []],
        )
        for author_bio in parsed.get('author_bios') or []
        if author_bio.get('bio')
      ],
      prompt_tokens=completion.usage.prompt_tokens,
      completion_tokens=completion.usage.completion_tokens,
    )


def parse_json_response(content: str) -> dict:
  """Parse a JSON object from an LLM response, which may be wrapped in a code fence."""
  match = re.search(r'```(?:json)?\s*(.*?)```', content, re.DOTALL)
  return json.loads(match.group(1) if match else content)


DescriptionJobState = Literal['To Extract', 'Extracting', 'To Review', 'Reviewing', 'Done', 'Errored']
DescriptionJobStatus = Literal['', 'Description Extracted', 'No Description Found', 'Errored']


@dataclass
class DescriptionJob:
  ocaid: str
  extractor: DescriptionExtractor
  batch_id: int | None = None
  process_id_str: str = ''

  state: DescriptionJobState = 'To Extract'
  status: DescriptionJobStatus = ''
  extractor_result: ResultStat[DescriptionResult] | None = None

  def to_db_dict(self) -> dict:
    result = self.extractor_result.result if self.extractor_result else None
    results_dict = self.extractor_result.to_dict() if self.extractor_result else None
    if results_dict and result:
      results_dict['result'] = result.to_dict()

    return {
      'job_type': 'description',
      'state': self.state,
      'status': self.status,
      'process_id_str': self.process_id_str,
      'tocky_version': get_tocky_version(),
      'batch_id': self.batch_id,
      'success': bool(self.extractor_result and self.extractor_result.success),
      'input_book': {
        'type': 'ia_book',
        'ia_id': self.ocaid,
      },
      'ocaid': self.ocaid,
      'extractor': {
        'type': self.extractor.name,
        'options': self.extractor.P.__dict__,
        'results': results_dict,
      },
      'error': str(self.extractor_result.error) if self.extractor_result and self.extractor_result.error else None,
      'pages': [page.leaf_num for page in self.extractor.pages or []],
      'page_types': [page.page_type for page in self.extractor.pages or []],
      'raw_ocr': self.extractor.raw_ocr,
      **(result.to_dict() if result else {}),
    }

  def to_response_dict(self) -> dict:
    return {k: v for k, v in self.to_db_dict().items() if k != 'raw_ocr'}


def process_description_job(
  ocaid: str,
  extractor: DescriptionExtractor,
  push: bool = False,
  batch_id: int | None = None,
  process_id_str: str = '',
) -> DescriptionJob:
  job = DescriptionJob(ocaid=ocaid, extractor=extractor, batch_id=batch_id, process_id_str=process_id_str)
  job_id = 0
  if push:
    job_id = push_to_toc_queue(job.to_db_dict())
    extractor.expense_tracker = DatabaseExpenseTracker()
    extractor.job_id = job_id
    extractor.batch_id = batch_id

  def set_state(new_state: DescriptionJobState):
    job.state = new_state
    if push:
      update_toc_queue(job_id, job.to_db_dict())

  set_state('Extracting')
  job.extractor_result = run_with_result_stats(lambda: extractor.extract(ocaid))

  if job.extractor_result.error is not None:
    job.status = 'Errored'
    set_state('Errored')
    return job

  job.status = 'Description Extracted' if job.extractor_result.result.description else 'No Description Found'
  set_state('To Review')
  return job
