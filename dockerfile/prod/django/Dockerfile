FROM education:1.0.0

WORKDIR /home/app

COPY . .

RUN chmod +x /home/app/start.sh

# CMD /bin/bash
ENTRYPOINT ["/home/app/start.sh"]
