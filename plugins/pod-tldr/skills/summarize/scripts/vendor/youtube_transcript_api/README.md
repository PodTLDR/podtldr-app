# youtube-transcript-api 1.2.6, bundled

A copy of [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) 1.2.6 by Jonas Depoix, under the MIT License in [LICENSE](LICENSE). `fetch_transcript.py` imports it from here, so fetching a transcript installs nothing.

Changes from the release:

- `_http.py` is new. It replaces `requests` and `defusedxml` with Python's standard library, and `_api.py`, `_errors.py` and `_transcripts.py` import from it.
- `YouTubeTranscriptApi` takes no `proxy_config`. `proxies.py` stays because the error messages use it. The usual proxy environment variables work.
- Error messages send reports to Pod TLDR's issues, since this copy is changed.
- The command line, the formatters and the tests are left out.

To update it, copy the same files from the new release, make the changes above again, change the version in this file, and fetch a real video.
