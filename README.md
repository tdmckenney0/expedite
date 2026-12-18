# Expedite: Data Management System

A quick solution to managing data in an office setting.

## Requirements

 - Sqlite 3
 - PHP 7.1<
 - Composer

## Running with Docker

```sh
docker compose up -d --build
```

Then open `http://localhost:7070/` and log in with User name `expedite` and password `expedite`.

The SQLite database is created from `expedite.sql` on first start. It is stored in the `expedite-data` volume, and uploaded documents are stored in the `expedite-documents` volume. Both survive `docker compose down`. To start over with a fresh database, run `docker compose down -v`.

The image uses PHP 7.2 to match the locked CakePHP 2.10.11. CakePHP's SQLite driver breaks on PHP 7.4+, so upgrade CakePHP before you move to a newer PHP.

## Installation

1. Run `composer install` to install composer's components.
2. Run `cat expedite.sql | sqlite3 expedite.sqlite` in the root of the project.
3. Run `php -S localhost:7070`
4. Navigate to `http://localhost:7070/`
5. Login with User name `expedite` and password `expedite`
