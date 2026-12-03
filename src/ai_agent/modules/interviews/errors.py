from ai_agent.core.errors import AppError


class InterviewNotFoundError(AppError):
    # Also for other users' interviews: we don't confirm that someone else's id exists.
    status = 404
    code = "interview_not_found"
    title = "Interview not found."


class InterviewBusyError(AppError):
    status = 409
    code = "interview_busy"
    title = "This interview is already working on a step. Try again in a moment."


class NotAwaitingAnswerError(AppError):
    status = 409
    code = "not_awaiting_answer"
    title = "This interview isn't waiting for an answer. Call /continue to get the next step."


class QuestionMismatchError(AppError):
    # Most often a retried answer that was already accepted.
    status = 409
    code = "question_mismatch"
    title = "That question isn't the one waiting for an answer."


class WrongDocumentKindError(AppError):
    status = 422
    code = "wrong_document_kind"
    title = "resume_id must be a resume and job_description_id a job description."


class LeaseLostError(AppError):
    """A step ran so long that its lease ran out and another request took over."""

    status = 409
    code = "interview_busy"
    title = "This interview is already working on a step. Try again in a moment."


class UnsupportedAudioError(AppError):
    status = 415
    code = "unsupported_audio"
    title = "Send the spoken answer as WAV audio."


class AudioTooLargeError(AppError):
    status = 413
    code = "audio_too_large"
    title = "That recording is too long. Keep answers under about 4 minutes."


class NoSpeechError(AppError):
    status = 422
    code = "no_speech"
    title = "We couldn't hear an answer. Check your microphone and try again."


class AnswerTooLongError(AppError):
    status = 422
    code = "answer_too_long"
    title = "That answer is too long. Keep it under about 4 minutes."
