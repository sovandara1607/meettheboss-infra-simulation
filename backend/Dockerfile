FROM scratch AS binaries
ARG BIN=server
COPY dist/${BIN} /entry
FROM scratch
COPY --from=binaries /entry /entry
USER 65532
ENTRYPOINT ["/entry"]
