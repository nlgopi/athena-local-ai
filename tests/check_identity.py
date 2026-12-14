"""Read commit metadata from stdin. Avoid leaking matched values into CI logs."""
import re
import sys

for line in sys.stdin:
    for email in re.findall(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", line.lower()):
        if email != "noreply@github.com" and not email.endswith(("@users.noreply.github.com", "@noreply.github.com")):
            sys.exit("Review a non-noreply email in commit metadata before publishing.")
