CREATE DATABASE IF NOT EXISTS webagent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE webagent;

CREATE TABLE IF NOT EXISTS sites (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    url VARCHAR(512) NOT NULL,
    status ENUM('pending','running','paused','completed','failed') DEFAULT 'pending',
    depth_limit TINYINT DEFAULT 3,
    max_pages SMALLINT DEFAULT 100,
    notes VARCHAR(255) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS pages (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    site_id BIGINT NOT NULL,
    url VARCHAR(512) NOT NULL,
    depth INT DEFAULT 0,
    title VARCHAR(512),
    summary TEXT,
    html LONGTEXT,
    raw_text LONGTEXT,
    page_type VARCHAR(32) DEFAULT 'functional',
    vector_id VARCHAR(64),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uniq_site_url (site_id, url),
    CONSTRAINT fk_pages_site FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS functional_paths (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    site_id BIGINT NOT NULL,
    page_id BIGINT NOT NULL,
    action_path JSON NOT NULL,
    action_label VARCHAR(255) NOT NULL,
    xpath TEXT,
    metadata JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_path_site FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
    CONSTRAINT fk_path_page FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS crawl_tasks (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    site_id BIGINT NOT NULL,
    task_id VARCHAR(128) NOT NULL,
    status VARCHAR(32) DEFAULT 'pending',
    error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_crawl_site FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
    UNIQUE KEY uniq_task_id (task_id)
) ENGINE=InnoDB;
