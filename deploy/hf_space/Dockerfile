# Motifin Dili: "kilimini yorumlat" API'si, Hugging Face Spaces (Docker) için (kararlar K-027).
# Bu klasör doğrudan kullanılmaz: scripts/build_hf_space.py kodu, bilgi tabanını ve klasik motif modelini
# outputs/hf_space/ altında bu dosyalarla birleştirir; Space'e o klasör yüklenir.
FROM python:3.14-slim

# OpenCV (headless) için tek sistem kütüphanesi
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces kapsayıcıyı 1000 numaralı kullanıcıyla çalıştırır
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=2 \
    MOTIF_OZNITELIK=klasik \
    AZAMI_ANALIZ=20 \
    IZINLI_KOKENLER=__KOKEN__ \
    MUZE_ADRESI=__MUZE__
WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt
COPY --chown=user . .

EXPOSE 7860
# Erişim günlüğü kapalı: istek adresleri ve analiz kimlikleri günlüğe yazılmaz
CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860", "--no-access-log"]
