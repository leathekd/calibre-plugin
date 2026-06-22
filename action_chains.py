__copyright__ = "2018, BookFusion <legal@bookfusion.com>"
__license__ = "GPL v3"

from os import path

from qt.core import QThread

from calibre_plugins.action_chains.actions.base import ChainAction
from calibre_plugins.bookfusion.check_worker import CheckWorker
from calibre_plugins.bookfusion.logger import Logger
from calibre_plugins.bookfusion.upload_manager import UploadManager

# action chains plugin reference:
# https://www.mobileread.com/forums/showthread.php?p=4102834&postcount=389


class SendToBookFusion(ChainAction):
    name = "Send to BookFusion"
    support_scopes = True

    def start(self, book_ids):
        self.worker = None
        self.valid_book_ids = None

        self.logger.info(f"Start sync: book_ids={book_ids}")

        self.in_progress = True
        self.total = len(book_ids)

        self.worker_thread = QThread(self)

        self.worker = CheckWorker(self.db, self.logger, book_ids)
        self.worker.finished.connect(self.finish_check)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.limitsAvailable.connect(self.apply_limits)
        self.worker.resultsAvailable.connect(self.apply_results)
        self.worker.aborted.connect(self.abort)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.start)
        self.worker_thread.start()

    def apply_limits(self, limits):
        self.logger.info(f"Limits: {limits}")
        self.limits = limits

    def apply_results(self, books_count, valid_ids):
        self.logger.info(
            f"Check results: books_count={books_count}; valid_ids={valid_ids}"
        )
        self.valid_book_ids = valid_ids
        self.books_count = books_count

    def finish_check(self):
        if self.valid_book_ids:
            is_filesize_exceeded = len(self.valid_book_ids) < self.books_count
            is_total_books_exceeded = (
                self.limits["total_books"]
                and self.books_count > self.limits["total_books"]
            )

            if is_filesize_exceeded or is_total_books_exceeded:
                if self.limits["message"]:
                    self.logger.error(f"Canceled because {self.limits['message']}.")
                    self.in_progress = False
                else:
                    self.start_sync()
            else:
                self.start_sync()
        else:
            if self.in_progress:
                self.in_progress = False

    def start_sync(self):
        self.worker_thread = QThread(self)

        book_ids = self.valid_book_ids
        if self.limits["total_books"]:
            book_ids = book_ids[: self.limits["total_books"]]

        self.valid_ids = book_ids

        self.total = len(book_ids)

        self.worker = UploadManager(
            self.db,
            self.logger,
            book_ids,
            True,
        )

        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.refresh_gui)
        self.worker.aborted.connect(self.abort)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.start)
        self.worker_thread.start()

    def abort(self, error):
        self.logger.error(f"Error: {error}")
        self.in_progress = False

    def refresh_gui(self):
        self.gui.current_db.data.refresh()
        self.gui.library_view.model().resort()

    def run(self, gui, settings, chain):
        self.gui = gui
        self.db = gui.current_db.new_api
        self.logger = Logger(
            path.join(self.db.library_path, "bookfusion_action_chain_sync.log")
        )

        ids = list(chain.scope().get_book_ids())
        self.start(ids)
