FROM api-runtime
COPY --chown=appuser:appuser worker ./worker
EXPOSE 9090
HEALTHCHECK --interval=10s --timeout=4s --start-period=15s --retries=3 \
    CMD ["arq", "--check", "worker.settings.WorkerSettings"]
CMD ["arq", "worker.settings.WorkerSettings"]
