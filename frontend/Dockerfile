FROM scratch AS static
COPY out/ /site/
FROM scratch
COPY --from=static /site /site
COPY dist/web /web
USER 65532
ENTRYPOINT ["/web"]
