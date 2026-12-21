ARG BUILD_FROM=alpine:3.23
FROM $BUILD_FROM

# rtl_433 + RTL-SDR driver + Python (all from Alpine community)
RUN apk add --no-cache python3 rtl-sdr rtl_433

COPY app /app
WORKDIR /app
CMD ["python3", "-u", "/app/server.py"]
