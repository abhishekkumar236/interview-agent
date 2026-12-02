from ai_agent.core.errors import AppError


class EmailTakenError(AppError):
    status = 409
    code = "email_taken"
    title = "An account with this email already exists."


class InvalidCredentialsError(AppError):
    # Same answer for unknown email and wrong password, so it doesn't reveal who has an account.
    status = 401
    code = "invalid_credentials"
    title = "Email or password is incorrect."


class InvalidRefreshTokenError(AppError):
    status = 401
    code = "invalid_refresh_token"
    title = "Your session has ended. Sign in again."


class NotAuthenticatedError(AppError):
    status = 401
    code = "not_authenticated"
    title = "Sign in to continue."

    def headers(self) -> dict[str, str]:
        return {"WWW-Authenticate": "Bearer"}


class PasswordIncorrectError(AppError):
    # 403, not 401: the user is signed in; this action needs the password as well.
    status = 403
    code = "password_incorrect"
    title = "The password is incorrect."
