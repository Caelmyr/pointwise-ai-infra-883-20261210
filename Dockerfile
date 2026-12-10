FROM python:3.11-slim
WORKDIR /press
ENV PYTHONPATH=/press/src PYTHONDONTWRITEBYTECODE=1
COPY . /press
EXPOSE 8080
CMD ["python3", "-m", "relief_fit", "--db", "/work/press.sqlite3", "serve", "--host", "0.0.0.0"]
