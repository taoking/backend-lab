FROM composer:2.9.7@sha256:02062f7719ec9433a9d4256cfba1c792db96dc9db60a4a92e48264c9e166b877 AS composer_binary
FROM ghcr.io/roadrunner-server/roadrunner:3.3.2@sha256:2d7d5af0bc7ec1c25db47f18e2ff1c3272d04ed9edfd37514a8815c178389114 AS roadrunner

FROM php:8.4.28-fpm-bookworm@sha256:e4b1eec29a5be22428aa93fb43da75a0e39006e403da0c3e93631dde92f067df AS php_runtime
WORKDIR /lab
RUN docker-php-ext-install -j2 pcntl sockets

FROM php_runtime AS dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends unzip \
    && rm -rf /var/lib/apt/lists/*
COPY --from=composer_binary /usr/bin/composer /usr/local/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --no-scripts --prefer-dist --no-progress \
    && composer check-platform-reqs --no-dev

FROM php_runtime
RUN mkdir -p bootstrap/cache public storage/logs
COPY --from=dependencies /lab/vendor ./vendor
COPY --from=roadrunner /usr/bin/rr /usr/local/bin/rr
COPY artisan composer.json ./
COPY app/ ./app/
COPY bootstrap/ ./bootstrap/
COPY config/ ./config/
COPY routes/ ./routes/
RUN php -r 'require "vendor/autoload.php";'
