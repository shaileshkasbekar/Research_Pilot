-- ResearchPilot: one-time MySQL setup.
-- Run as the MySQL root user (MySQL Workbench or: mysql -u root -p < setup_mysql.sql).
-- BEFORE running: replace YOUR_PASSWORD below with your own password
-- (use only letters and digits to keep the DATABASE_URL simple).

CREATE DATABASE IF NOT EXISTS researchpilot
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'researchpilot'@'localhost' IDENTIFIED BY 'YOUR_PASSWORD';

-- The app user gets rights on its own database only (principle of least privilege).
GRANT ALL PRIVILEGES ON researchpilot.* TO 'researchpilot'@'localhost';
FLUSH PRIVILEGES;

-- The tables (users, research_projects, research_questions, sources, evidence,
-- verification, reports, agent_logs) are created automatically when the backend starts.
