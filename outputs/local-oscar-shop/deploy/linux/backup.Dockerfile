FROM restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a AS restic
FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7
RUN apt-get update && apt-get install --no-install-recommends -y python3 ca-certificates \
  && rm -rf /var/lib/apt/lists/*
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY linux/maintenance /usr/local/bin/maintenance
COPY linux/backup_loop.py /usr/local/bin/backup_loop.py
COPY linux/restore_to_new.py /usr/local/bin/restore_to_new.py
RUN find /usr/local/bin/maintenance -type f -exec sed -i 's/\r$//g' {} \; \
  && chmod +x /usr/local/bin/maintenance/backup
ENTRYPOINT ["python3", "/usr/local/bin/backup_loop.py"]
