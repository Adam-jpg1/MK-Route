FROM rust:1-bookworm AS build
WORKDIR /app
COPY Cargo.* ./
COPY src src
RUN cargo build --release --locked
FROM debian:bookworm-slim
COPY --from=build /app/target/release/mk-route /usr/local/bin/
USER 65532:65532
ENTRYPOINT ["mk-route"]
