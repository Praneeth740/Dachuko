"""The pinned youtube-transcript-api really raises what we catch.

Only the HTTP session is faked; the library parses the responses itself.
"""

import json
from functools import partial

import pytest
import requests
from youtube_transcript_api import (
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
)

import app.ingestion.youtube_transcript as transcript


def response(body, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()
    return result


class FakeSession(requests.Session):
    def __init__(self, innertube, page_status=200):
        super().__init__()
        self.innertube = innertube
        self.page_status = page_status

    def get(self, url, **kwargs):
        return response('"INNERTUBE_API_KEY": "key"', self.page_status)

    def post(self, url, **kwargs):
        return response(json.dumps(self.innertube))


OK = {"status": "OK"}
FRENCH_ONLY = {
    "playerCaptionsTracklistRenderer": {
        "captionTracks": [
            {"baseUrl": "https://x", "name": {"runs": [{"text": "French"}]}, "languageCode": "fr"}
        ]
    }
}


@pytest.mark.parametrize(
    "session, library_error, code",
    [
        (FakeSession({"playabilityStatus": OK}), TranscriptsDisabled, "TRANSCRIPT_UNAVAILABLE"),
        (FakeSession({"playabilityStatus": OK, "captions": FRENCH_ONLY}), NoTranscriptFound, "TRANSCRIPT_UNAVAILABLE"),
        (
            FakeSession({"playabilityStatus": {"status": "LOGIN_REQUIRED", "reason": "Sign in to confirm you\u2019re not a bot"}}),
            RequestBlocked,
            "TRANSCRIPT_BLOCKED",
        ),
        (FakeSession({}, page_status=429), IpBlocked, "TRANSCRIPT_BLOCKED"),
    ],
)
def test_library_errors_reach_our_codes(monkeypatch, session, library_error, code):
    monkeypatch.setattr(
        transcript, "YouTubeTranscriptApi", partial(YouTubeTranscriptApi, http_client=session)
    )

    with pytest.raises(transcript.TranscriptUnavailableError) as raised:
        transcript.fetch_youtube_transcript("https://youtu.be/dQw4w9WgXcQ")

    assert type(raised.value.__cause__) is library_error
    assert raised.value.code == code
