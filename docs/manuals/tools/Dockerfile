# Document toolchain for the Challenge Hub manuals: Markdown -> .docx (python-docx), .docx -> .pdf (LibreOffice, indexes
# updated), PDF pages -> PNG (poppler), diagrams (Graphviz, matplotlib). Build:  docker build -t chub-docs:1 docs/manuals/tools
FROM debian:12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-docx python3-lxml python3-pil python3-matplotlib python3-yaml graphviz \
      libreoffice-writer-nogui python3-uno \
      fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core fonts-liberation2 fonts-noto-core fonts-noto-mono \
      poppler-utils \
 && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends python3-defusedxml && rm -rf /var/lib/apt/lists/*
ENV HOME=/tmp
