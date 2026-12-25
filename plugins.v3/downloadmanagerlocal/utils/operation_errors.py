"""宿主适配器可能返回的协议、传输和持久化错误。"""

from bencode import BTFailure
from qbittorrentapi import APIError
from sqlalchemy.exc import SQLAlchemyError
from transmission_rpc import TransmissionError

STORAGE_ERRORS = (OSError, SQLAlchemyError, RuntimeError, ValueError, TypeError, LookupError)
DOWNLOADER_ERRORS = (APIError, TransmissionError, OSError, RuntimeError, ValueError, TypeError,
                     LookupError, AttributeError, OverflowError)
OPERATION_ERRORS = (*DOWNLOADER_ERRORS, SQLAlchemyError, BTFailure)
