from ai_agent.core.errors import AppError


class DocumentNotFoundError(AppError):
    # Also for other users' documents: we don't confirm that someone else's id exists.
    status = 404
    code = "document_not_found"
    title = "Document not found."


class DocumentTooLargeError(AppError):
    status = 413
    code = "document_too_large"
    title = "The document is too large."


class UnsupportedFileTypeError(AppError):
    status = 415
    code = "unsupported_file_type"
    title = "Upload a PDF, a Word (.docx) file or plain text."


class EmptyDocumentError(AppError):
    status = 422
    code = "empty_document"
    title = "The document is empty."


class DocumentNotReadyError(AppError):
    status = 409
    code = "document_not_ready"
    title = "The document is still being processed, or processing failed."


class UploadConflictError(AppError):
    status = 409
    code = "upload_conflict"
    title = "The document changed while uploading. Try again."


class UnreadableDocumentError(Exception):
    """
    Text can't be taken out of this file. Retrying won't help, so the document fails at once.
    `code` is stored on the document and shown to the user, e.g. "no_text_found" (a scanned PDF).
    """

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
