# syntax=docker/dockerfile:1

# --- Stage 1: fetch CakePHP via Composer (installs into ./Vendor per composer.json) ---
FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --no-progress --prefer-dist

# --- Stage 2: runtime ---
# PHP 7.2 matches the locked CakePHP 2.10.11. Don't bump to 7.4 without upgrading
# CakePHP too: on 7.4 its SQLite driver casts PDORow to array, which comes back empty,
# so every model loses its schema and login fails.
FROM php:7.2-cli-alpine

# zip: DOCX/ODT export (app/Vendor/DocxWriter.php, OdtWriter.php)
# sqlite: CLI used to seed the database on first start
COPY --from=mlocati/php-extension-installer /usr/bin/install-php-extensions /usr/local/bin/
RUN install-php-extensions zip \
 && apk add --no-cache sqlite

WORKDIR /app
COPY . .
COPY --from=vendor /app/Vendor ./Vendor

# CakePHP's tmp tree is gitignored, so create it; plus upload storage and the DB volume.
RUN mkdir -p app/tmp/cache/models app/tmp/cache/persistent app/tmp/cache/views \
             app/tmp/logs app/tmp/sessions app/tmp/tests \
             plugins/Documents/Storage /data \
 && chown -R www-data:www-data app/tmp plugins/Documents/Storage /data \
 && chmod +x docker-entrypoint.sh

ENV EXPEDITE_DB=/data/expedite.sqlite

USER www-data
EXPOSE 7070
VOLUME ["/data", "/app/plugins/Documents/Storage"]

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["php", "-S", "0.0.0.0:7070", "-t", "/app"]
