FROM docker.arvancloud.ir/postgres:17-alpine

RUN cp /dev/null /etc/apk/repositories && \
    echo "https://mirror.mobinhost.com/alpine/v3.22/main" >> /etc/apk/repositories && \
    echo "https://mirror.mobinhost.com/alpine/v3.22/community" >> /etc/apk/repositories && \
    apk update && \
    apk upgrade && \
    apk add --no-cache dcron aws-cli bash

WORKDIR /scripts

COPY dockerfile/prod/db_backup/scripts/run_backup.sh /scripts/run_backup.sh
COPY dockerfile/prod/db_backup/scripts/backup-cron /etc/crontabs/root

RUN chmod 755 /scripts/run_backup.sh \
    && chmod 600 /etc/crontabs/root \
    && mkdir -p /backups/db

ENTRYPOINT []

CMD ["busybox", "crond", "-f", "-l", "8"]
