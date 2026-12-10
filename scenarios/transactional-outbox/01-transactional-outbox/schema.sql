CREATE TABLE orders (
    order_id VARCHAR(32) PRIMARY KEY,
    amount_cents INT NOT NULL
) ENGINE=InnoDB;

CREATE TABLE outbox (
    event_id VARCHAR(32) PRIMARY KEY,
    order_id VARCHAR(32) NOT NULL,
    amount_cents INT NOT NULL,
    sent_at DATETIME(6) NULL,
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
) ENGINE=InnoDB;

CREATE TABLE processed_events (
    event_id VARCHAR(32) PRIMARY KEY
) ENGINE=InnoDB;

-- event_id deliberately has no unique constraint on the effect table.
CREATE TABLE ledger (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_id VARCHAR(32) NOT NULL,
    order_id VARCHAR(32) NOT NULL,
    amount_cents INT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
) ENGINE=InnoDB;
