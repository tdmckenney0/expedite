# syntax=docker/dockerfile:1

# --- Stage 1: PHP and the extensions the app needs ---
FROM php:8.5-cli-alpine AS base

# intl: required by CakePHP
# zip: DOCX/ODT export (app/Vendor/DocxWriter.php, OdtWriter.php)
# sqlite: CLI used to seed the database on first start
COPY --from=mlocati/php-extension-installer /usr/bin/install-php-extensions /usr/local/bin/
RUN install-php-extensions intl zip \
 && apk add --no-cache sqlite

# --- Stage 2: fetch CakePHP via Composer, checked against the PHP it will run on ---
FROM base AS vendor
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-interaction --no-progress --prefer-dist

# --- Stage 3: runtime ---
FROM base

WORKDIR /app
COPY . .
COPY --from=vendor /app/vendor ./vendor

# CakePHP's tmp tree is gitignored, so create it; plus upload storage and the DB volume.
RUN mkdir -p app/tmp/cache/models app/tmp/cache/persistent app/tmp/cache/views \
             app/tmp/logs app/tmp/sessions app/tmp/tests \
             plugins/Documents/Storage /data \
 && chown -R www-data:www-data app/tmp plugins/Documents/Storage /data \
 && chmod +x docker-entrypoint.sh app/Console/cake

ENV EXPEDITE_DB=/data/expedite.sqlite

USER www-data
EXPOSE 7070
VOLUME ["/data", "/app/plugins/Documents/Storage"]

ENTRYPOINT ["/app/docker-entrypoint.sh"]
# Serve app/webroot only. Serving /app would expose uploads, and run any uploaded PHP file.
CMD ["php", "-S", "0.0.0.0:7070", "-t", "/app/app/webroot"]
