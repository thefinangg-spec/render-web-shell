FROM alpine:3.21

RUN apk add --no-cache ttyd bash \
    && adduser -D -h /home/shell shelluser

USER shelluser
WORKDIR /home/shell

ENV PORT=10000

EXPOSE 10000

CMD ["sh", "-c", "if [ -z \"$SHELL_PASSWORD\" ]; then echo 'SHELL_PASSWORD must be set in Render environment variables' >&2; exit 1; fi; exec ttyd --port \"$PORT\" --credential \"shell:$SHELL_PASSWORD\" --writable bash"]
