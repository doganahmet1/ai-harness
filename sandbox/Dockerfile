# ai-harness kod sandbox'ı: ağ kapalı çalıştırılır (bkz. app/tools/code.py)
# Derleme (sunucuda bir kez, internet gerekir):  make sandbox
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install \
    numpy pandas scipy matplotlib \
    openpyxl xlsxwriter python-docx python-pptx reportlab pypdf \
    tabulate python-dateutil
# Türkçe karakterler için varsayılan font
RUN mkdir -p /etc/matplotlib && echo "font.family: DejaVu Sans" > /etc/matplotlib/matplotlibrc
WORKDIR /work
