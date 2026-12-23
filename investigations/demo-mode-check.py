import urllib.error
import urllib.request

for path in [
    "/logs",
    "/traces",
    "/activity",
    "/payments",
    "/investigations",
    "/openapi.json",
    "/tickets",
    "/tickets/13",
]:
    try:
        response = urllib.request.urlopen("http://127.0.0.1:8000" + path)
        print(path, response.status)
    except urllib.error.HTTPError as error:
        print(path, error.code)

body = (
    b'{"title":"Demo check","description":"Checking that demo mode refuses '
    b'writes.","reporter":"Check","category":"Other","priority":"P3"}'
)
request = urllib.request.Request(
    "http://127.0.0.1:8000/api/tickets",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    print("POST /api/tickets", urllib.request.urlopen(request).status)
except urllib.error.HTTPError as error:
    print("POST /api/tickets", error.code, error.read().decode()[:90])
