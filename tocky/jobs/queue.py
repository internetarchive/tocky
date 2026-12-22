import json

import requests

from tocky.env import get_env


def push_to_toc_queue(record: dict) -> int:
  resp = requests.put(
      f'{get_env().TOCKY_INTERNAL_URL}/push',
      headers={
          'X-API-KEY': get_env().TOCKY_SERVER_KEY,
          'Content-Type': 'application/json',
      },
      data=json.dumps(record)
  ).json()
  return resp['id']

def update_toc_queue(row_id: int, record: dict):
  return requests.post(
      f'{get_env().TOCKY_INTERNAL_URL}/update/{row_id}',
      headers={
          'X-API-KEY': get_env().TOCKY_SERVER_KEY,
          'Content-Type': 'application/json',
      },
      data=json.dumps(record)
  ).json()
