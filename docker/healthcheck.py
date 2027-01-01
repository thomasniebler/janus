"""Container health: does the Janus server answer at all?

Any HTTP answer counts. The health endpoint also answers 500 while a mailbox is unreachable, and
400 when ``localhost`` is not an allowed host; neither means that the container is broken.
"""

import http.client
import os
import sys

connection = http.client.HTTPConnection("127.0.0.1", int(os.environ.get("PORT", "8080")), timeout=8)
try:
    connection.request("GET", "/api/status/health")
    connection.getresponse().read()
except (OSError, http.client.HTTPException) as exc:
    sys.exit(f"Janus does not answer: {exc!r}")
