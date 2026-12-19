# Expedite: Data Management System

A quick solution to managing data in an office setting.

## Requirements

 - Sqlite 3
 - PHP 8.0 to 8.5 with the `intl`, `pdo_sqlite` and `zip` extensions (tested on 8.5)
 - Composer

## Running with Docker

```sh
docker compose up -d --build
```

Then open `http://localhost:7070/` and log in with User name `expedite` and password `expedite`.

The SQLite database is created from `expedite.sql` on first start. It is stored in the `expedite-data` volume, and uploaded documents are stored in the `expedite-documents` volume. Both survive `docker compose down`. To start over with a fresh database, run `docker compose down -v`.

The image runs PHP 8.5 and [pieceofcake2/cakephp](https://github.com/pieceofcake2/cakephp), a maintained fork of CakePHP 2. The original CakePHP 2 is no longer supported and does not run on PHP 8.

## Installation

1. Run `composer install` to install composer's components.
2. Run `cat expedite.sql | sqlite3 expedite.sqlite` in the root of the project.
3. Run `mkdir -p app/tmp/cache/models app/tmp/cache/persistent app/tmp/cache/views app/tmp/logs`
4. Run `php -S localhost:7070 -t app/webroot`
5. Navigate to `http://localhost:7070/`
6. Login with User name `expedite` and password `expedite`

**Always serve `app/webroot`, never the root of the project.** Anything else makes the database and uploaded documents public, and lets anyone run an uploaded PHP file.

## Console

Run shells with `app/Console/cake`, for example `app/Console/cake documents clean` to delete stored files that no longer belong to a document. With Docker, use `docker compose exec expedite app/Console/cake documents clean`.

## Testing

```sh
docker build -t expedite-smoke . && python3 tests/smoke.py expedite-smoke
```

This starts a throwaway container and checks logins, permissions, every module, uploads and the console.
