# Production Dockerfile for AWS Lambda deployment
# Use AWS Lambda Python runtime (arm64 for cost/performance, change to x86_64 if needed)
FROM public.ecr.aws/lambda/python:3.13-arm64

WORKDIR ${LAMBDA_TASK_ROOT}

# Install system dependencies for spaCy (using dnf instead of yum)
RUN dnf install -y gcc gcc-c++ && dnf clean all

# Copy dependency files first (for better layer caching)
COPY pyproject.toml poetry.lock ./

# Install Poetry and production dependencies
RUN pip install --upgrade pip \
    && pip install poetry \
    && poetry config virtualenvs.create false \
    && poetry install --only main --no-interaction --no-ansi

# Install spaCy and pre-download model (using direct URL)
RUN pip install spacy && \
    pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl

# Install additional required packages
RUN pip install --no-cache-dir mangum psycopg2-binary

# Copy application code
COPY src/ ${LAMBDA_TASK_ROOT}/src/
COPY alembic.ini ${LAMBDA_TASK_ROOT}/

# Set permissions for Lambda execution
RUN chmod 755 ${LAMBDA_TASK_ROOT}/src/lambda_handler.py

# Set the Lambda handler
CMD [ "src.lambda_handler.handler" ]