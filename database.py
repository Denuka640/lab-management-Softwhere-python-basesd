import os
from contextlib import contextmanager
from typing import Generator

import bcrypt
import pymysql
from pymysql.cursors import DictCursor

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "lab_timetable_db")


def get_server_connection() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def get_db_connection() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


@contextmanager
def db_transaction() -> Generator[DictCursor, None, None]:
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            yield cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db() -> Generator[pymysql.connections.Connection, None, None]:
    conn = get_db_connection()
    try:
        yield conn
    finally:
        conn.close()


def ensure_column_exists(
    cursor: DictCursor,
    table_name: str,
    column_name: str,
    column_definition: str,
) -> bool:
    """Add a missing column to an existing table without touching existing data."""
    cursor.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
        """,
        (DB_NAME, table_name, column_name),
    )
    if cursor.fetchone()["cnt"] == 0:
        cursor.execute(f"ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {column_definition}")
        return True
    return False


def ensure_foreign_key_exists(
    cursor: DictCursor,
    table_name: str,
    constraint_name: str,
    fk_definition: str,
) -> bool:
    """Add a missing foreign key constraint if it isn't already on the table."""
    cursor.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND CONSTRAINT_NAME = %s
        """,
        (DB_NAME, table_name, constraint_name),
    )
    if cursor.fetchone()["cnt"] == 0:
        cursor.execute(
            f"ALTER TABLE `{table_name}` ADD CONSTRAINT `{constraint_name}` {fk_definition}"
        )
        return True
    return False


def init_database() -> None:
    server_conn = get_server_connection()
    try:
        with server_conn.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        server_conn.commit()
    finally:
        server_conn.close()

    with db_transaction() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS `batches` (
                `batch_id` INT NOT NULL AUTO_INCREMENT,
                `batch_code` VARCHAR(32) NOT NULL,
                `batch_name` VARCHAR(120) NOT NULL,
                `department` VARCHAR(120) NOT NULL DEFAULT '',
                `is_active` TINYINT(1) NOT NULL DEFAULT 1,
                `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (`batch_id`),
                UNIQUE KEY `uq_batches_batch_code` (`batch_code`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS `users` (
                `user_id` INT NOT NULL AUTO_INCREMENT,
                `username` VARCHAR(64) NOT NULL,
                `password_hash` VARCHAR(255) NOT NULL,
                `full_name` VARCHAR(120) NOT NULL,
                `role` ENUM('admin', 'user') NOT NULL DEFAULT 'user',
                `batch_id` INT NULL DEFAULT NULL,
                `must_change_password` TINYINT(1) NOT NULL DEFAULT 1,
                `is_active` TINYINT(1) NOT NULL DEFAULT 1,
                `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                PRIMARY KEY (`user_id`),
                UNIQUE KEY `uq_users_username` (`username`),
                KEY `idx_users_batch_id` (`batch_id`),
                CONSTRAINT `fk_users_batch` FOREIGN KEY (`batch_id`) REFERENCES `batches` (`batch_id`) ON DELETE SET NULL ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )

        # Backfill users.batch_id if the database was created before batch rep assignment was added
        ensure_column_exists(cursor, "users", "batch_id", "INT NULL DEFAULT NULL AFTER `role`")
        ensure_foreign_key_exists(
            cursor,
            "users",
            "fk_users_batch",
            "FOREIGN KEY (`batch_id`) REFERENCES `batches` (`batch_id`) ON DELETE SET NULL ON UPDATE CASCADE",
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS `labs` (
                `lab_id` INT NOT NULL AUTO_INCREMENT,
                `lab_code` VARCHAR(32) NOT NULL,
                `lab_name` VARCHAR(120) NOT NULL,
                `capacity` INT NOT NULL DEFAULT 30,
                `location` VARCHAR(120) NOT NULL DEFAULT '',
                `is_active` TINYINT(1) NOT NULL DEFAULT 1,
                `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (`lab_id`),
                UNIQUE KEY `uq_labs_lab_code` (`lab_code`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS `lab_bookings` (
                `booking_id` INT NOT NULL AUTO_INCREMENT,
                `lab_id` INT NOT NULL,
                `batch_id` INT NOT NULL,
                `requested_by` INT NOT NULL,
                `approved_by` INT NULL DEFAULT NULL,
                `booking_date` DATE NOT NULL,
                `start_time` TIME NOT NULL,
                `end_time` TIME NOT NULL,
                `purpose` VARCHAR(255) NOT NULL,
                `booking_type` ENUM('request', 'preset') NOT NULL DEFAULT 'request',
                `status` ENUM('pending', 'approved', 'rejected', 'cancelled') NOT NULL DEFAULT 'pending',
                `admin_remarks` VARCHAR(255) NULL DEFAULT NULL,
                `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                PRIMARY KEY (`booking_id`),
                KEY `idx_bookings_lab_date_status` (`lab_id`, `booking_date`, `status`),
                KEY `idx_bookings_batch_date` (`batch_id`, `booking_date`),
                KEY `idx_bookings_requested_by` (`requested_by`),
                CONSTRAINT `fk_bookings_lab` FOREIGN KEY (`lab_id`) REFERENCES `labs` (`lab_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
                CONSTRAINT `fk_bookings_batch` FOREIGN KEY (`batch_id`) REFERENCES `batches` (`batch_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
                CONSTRAINT `fk_bookings_requested_by` FOREIGN KEY (`requested_by`) REFERENCES `users` (`user_id`) ON DELETE RESTRICT ON UPDATE CASCADE,
                CONSTRAINT `fk_bookings_approved_by` FOREIGN KEY (`approved_by`) REFERENCES `users` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )

        cursor.execute("SELECT COUNT(*) AS cnt FROM `users`")
        row = cursor.fetchone()
        if row and row["cnt"] == 0:
            admin_hash = bcrypt.hashpw(b"Admin@123", bcrypt.gensalt()).decode("utf-8")
            cursor.execute(
                """
                INSERT INTO `users` (`username`, `password_hash`, `full_name`, `role`, `batch_id`, `must_change_password`, `is_active`)
                VALUES (%s, %s, %s, 'admin', NULL, 0, 1)
                """,
                ("admin", admin_hash, "System Administrator"),
            )
