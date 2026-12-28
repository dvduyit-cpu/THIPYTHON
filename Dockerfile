FROM python:3.12-slim
WORKDIR /app
COPY grader.py exams.json ./
RUN chmod -R a-w /app
USER 65534:65534
ENV PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /tmp
ENTRYPOINT ["python","-I","/app/grader.py"]
