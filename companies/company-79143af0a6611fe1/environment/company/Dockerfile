FROM python:3.13.3-slim-bookworm@sha256:56a11364ffe0fee3bd60af6d6d5209eba8a99c2c16dc4c7c5861dc06261503cc
COPY requirements.txt /company/requirements.txt
RUN pip install --no-cache-dir -r /company/requirements.txt
COPY . /company/
RUN mkdir /var/log/company && chown nobody /var/log/company
USER nobody
CMD ["python", "-I", "/company/task_company.py", "--log", "/var/log/company/events.jsonl"]
