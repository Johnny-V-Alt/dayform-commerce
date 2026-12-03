# Same official base as production; bake init scripts to normalize permissions/EOL.
FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7
COPY linux/init-app-db.sh /docker-entrypoint-initdb.d/10-app-db.sh
RUN sed -i 's/\r$//g' /docker-entrypoint-initdb.d/10-app-db.sh \
    && chmod 755 /docker-entrypoint-initdb.d/10-app-db.sh
