class AppError(Exception):
    """
    An error the client is allowed to see. Subclasses set `status`, `code` and `title`;
    the message passed to the constructor goes to the logs only.

    class EmailTakenError(AppError):
        status = 409
        code = "email_taken"
        title = "An account with this email already exists."
    """

    status: int = 500
    code: str = "internal_error"
    title: str = "Something went wrong."

    def headers(self) -> dict[str, str]:
        """Extra response headers, e.g. Retry-After on 429."""
        return {}
