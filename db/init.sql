CREATE TABLE users (
    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE devices (
    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asset_tag     TEXT NOT NULL UNIQUE,
    serial_number TEXT NOT NULL UNIQUE,
    type          TEXT NOT NULL CHECK (type IN ('laptop', 'desktop')),
    brand         TEXT NOT NULL,
    model         TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'in_stock'
                  CHECK (status IN ('in_stock', 'deployed', 'in_repair', 'retired')),
    assigned_to   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    purchase_date DATE,
    notes         TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- deployed needs an owner, stock/retired can't have one, in_repair can go either way
    CHECK (status <> 'deployed' OR assigned_to IS NOT NULL),
    CHECK (status NOT IN ('in_stock', 'retired') OR assigned_to IS NULL)
);

CREATE TABLE requests (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id   INTEGER REFERENCES devices(id) ON DELETE SET NULL,
    type        TEXT NOT NULL CHECK (type IN ('repair', 'replacement')),
    description TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'in_progress', 'done', 'rejected')),
    admin_note  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE device_history (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id  INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    actor_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action     TEXT NOT NULL,
    details    TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON devices (status);
CREATE INDEX ON requests (user_id);
CREATE INDEX ON device_history (device_id);


-- admins: admin123, users: user123
INSERT INTO users (username, full_name, password_hash, role) VALUES
('admin',         'System Admin',   'pbkdf2:sha256:600000$Ro1HLXuMYsDydKxS$6ad7f24dea590cf42b327f033e8c5f9c0cdcf4c7d2f1ecf4a1e68a8f17a975f8', 'admin'),
('kovacs.anna',   'Kovács Anna',    'pbkdf2:sha256:600000$zSxGsixEINoD3Zo5$874fe350d7953c1c51e736fa01b75f605ed03295717751bcd307a848a56070d2', 'admin'),
('nagy.peter',    'Nagy Péter',     'pbkdf2:sha256:600000$h8d47kueml2QT95S$d9a85d2510d5dc2dc6e0c3d4aea97c7b14dcd3ab8b1431e1438bfe71dca1af94', 'user'),
('szabo.eszter',  'Szabó Eszter',   'pbkdf2:sha256:600000$lLYbzMOO4mzTLwvr$a75e3dfd8240746a7f1ec5e13570b90f4f46589dfeccffec35fac3a72771477e', 'user'),
('toth.bence',    'Tóth Bence',     'pbkdf2:sha256:600000$dSHvE0WB9ARP4E03$4682fdf1b65e7f3500e1e65de19ebf32577405483f5faf3eb1ecafd29b5b6068', 'user'),
('horvath.lilla', 'Horváth Lilla',  'pbkdf2:sha256:600000$8feH4KSrC1Oaq3Gk$48d331682237481e26711793016b97797f2f53b551bad6a22066560268e69565', 'user'),
('varga.mate',    'Varga Máté',     'pbkdf2:sha256:600000$OKuom3LLUDftQ5IK$5e6b8228d7fb1e10ef7eecf793c253c51ba35334fa2d9a02345157342f7dff19', 'user');


INSERT INTO devices (asset_tag, serial_number, type, brand, model, status, assigned_to, purchase_date, notes)
SELECT v.tag, v.serial, v.type, v.brand, v.model, v.status, u.id, v.bought::date, v.notes
FROM (VALUES
    ('PC-0001', 'DL5440-7QK2M1', 'laptop',  'Dell',   'Latitude 5440',            'deployed',  'nagy.peter',    '2024-02-12', NULL),
    ('PC-0002', 'DL5440-8ZP4R7', 'laptop',  'Dell',   'Latitude 5440',            'deployed',  'szabo.eszter',  '2024-02-12', NULL),
    ('PC-0003', 'LNT14-PF4XK9A2', 'laptop', 'Lenovo', 'ThinkPad T14 Gen 4',       'in_repair', 'toth.bence',    '2024-05-03', 'Keyboard issue'),
    ('PC-0004', 'LNT14-PF4XK9B7', 'laptop', 'Lenovo', 'ThinkPad T14 Gen 4',       'deployed',  'horvath.lilla', '2024-05-03', NULL),
    ('PC-0005', 'HP840-5CD3401KQ', 'laptop', 'HP',    'EliteBook 840 G10',        'deployed',  'varga.mate',    '2024-09-20', NULL),
    ('PC-0006', 'HP800-4CE2190LM', 'desktop', 'HP',   'EliteDesk 800 G9',         'deployed',  'nagy.peter',    '2023-11-08', NULL),
    ('PC-0007', 'DO7010-3HJ8TQ2', 'desktop', 'Dell',  'OptiPlex 7010',            'deployed',  'admin',         '2023-06-15', NULL),
    ('PC-0008', 'DL7440-9XW1N3', 'laptop',  'Dell',   'Latitude 7440',            'deployed',  'kovacs.anna',   '2024-09-20', NULL),
    ('PC-0009', 'LNX1-PW0C3M8D', 'laptop',  'Lenovo', 'ThinkPad X1 Carbon Gen 11', 'deployed', 'toth.bence',    '2025-01-14', 'Loaner while PC-0003 is in repair'),
    ('PC-0010', 'HP840-5CD3401LR', 'laptop', 'HP',    'EliteBook 840 G10',        'in_stock',  NULL,            '2025-03-02', NULL),
    ('PC-0011', 'HP840-5CD3401LS', 'laptop', 'HP',    'EliteBook 840 G10',        'in_stock',  NULL,            '2025-03-02', NULL),
    ('PC-0012', 'DL5440-2MV6H4', 'laptop',  'Dell',   'Latitude 5440',            'in_stock',  NULL,            '2025-03-02', NULL),
    ('PC-0013', 'DL5440-2MV6H5', 'laptop',  'Dell',   'Latitude 5440',            'in_stock',  NULL,            '2025-03-02', NULL),
    ('PC-0014', 'LNT14-PF4XL2C1', 'laptop', 'Lenovo', 'ThinkPad T14 Gen 4',       'in_stock',  NULL,            '2025-06-18', NULL),
    ('PC-0015', 'DO7010-6RT2PL9', 'desktop', 'Dell',  'OptiPlex 7010',            'in_stock',  NULL,            '2024-10-07', NULL),
    ('PC-0016', 'DO7010-6RT2PM1', 'desktop', 'Dell',  'OptiPlex 7010',            'in_stock',  NULL,            '2024-10-07', NULL),
    ('PC-0017', 'HP800-4CE2190QA', 'desktop', 'HP',   'EliteDesk 800 G9',         'in_stock',  NULL,            '2024-10-07', NULL),
    ('PC-0018', 'LNM70-MJ0H4T2X', 'desktop', 'Lenovo', 'ThinkCentre M70q',        'in_stock',  NULL,            '2025-06-18', NULL),
    ('PC-0019', 'LNM70-MJ0H4T3Y', 'desktop', 'Lenovo', 'ThinkCentre M70q',        'in_stock',  NULL,            '2025-06-18', NULL),
    ('PC-0020', 'HP450-5CG2283NB', 'laptop', 'HP',    'ProBook 450 G9',           'in_repair', NULL,            '2023-04-21', 'Battery swelling'),
    ('PC-0021', 'HP800-MXL0451DK', 'desktop', 'HP',   'EliteDesk 800 G6',         'in_repair', NULL,            '2021-09-30', 'Power supply dead'),
    ('PC-0022', 'DL5490-1BQ7GX2', 'laptop',  'Dell',  'Latitude 5490',            'retired',   NULL,            '2019-03-11', 'End of life'),
    ('PC-0023', 'LNT480-PF1AB2C3', 'laptop', 'Lenovo', 'ThinkPad T480',           'retired',   NULL,            '2019-03-11', 'Cracked screen, not worth fixing'),
    ('PC-0024', 'HP800-MXL8320ZT', 'desktop', 'HP',   'EliteDesk 800 G4',         'retired',   NULL,            '2018-08-27', 'End of life'),
    ('PC-0025', 'HP450-5CG2283NC', 'laptop', 'HP',    'ProBook 450 G9',           'in_stock',  NULL,            '2023-04-21', NULL)
) AS v(tag, serial, type, brand, model, status, username, bought, notes)
LEFT JOIN users u ON u.username = v.username
ORDER BY v.tag;


INSERT INTO requests (user_id, device_id, type, description, status, admin_note, created_at, updated_at)
SELECT u.id, d.id, v.type, v.description, v.status, v.note,
       now() - (v.days_ago || ' days')::interval,
       now() - (v.days_ago || ' days')::interval + interval '1 day'
FROM (VALUES
    ('toth.bence',    'PC-0003', 'repair',      'The E, R and T keys stopped working.',          'in_progress', 'Sent to Lenovo service, gave you PC-0009 as a loaner.', 6),
    ('nagy.peter',    'PC-0001', 'replacement', 'Battery only lasts about an hour now.',          'open',        NULL,                                                    2),
    ('horvath.lilla', 'PC-0004', 'repair',      'Fan is super loud whenever I open Teams.',       'done',        'Cleaned out the fan, should be quiet now.',              14),
    ('varga.mate',    'PC-0005', 'replacement', 'Could I get a laptop with a bigger screen?',     'rejected',    'Not a reason for a replacement, ask for a monitor instead.', 9),
    ('szabo.eszter',  'PC-0002', 'repair',      'Wi-Fi keeps disconnecting every few minutes.',   'open',        NULL,                                                    1)
) AS v(username, tag, type, description, status, note, days_ago)
JOIN users u ON u.username = v.username
JOIN devices d ON d.asset_tag = v.tag;


INSERT INTO device_history (device_id, actor_id, action, details, created_at)
SELECT id, 1, 'created', 'Added to inventory', purchase_date
FROM devices;

INSERT INTO device_history (device_id, actor_id, action, details, created_at)
SELECT d.id, 1, 'deployed', 'Deployed to ' || u.full_name, d.purchase_date + 3
FROM devices d
JOIN users u ON u.id = d.assigned_to;

INSERT INTO device_history (device_id, actor_id, action, details, created_at)
SELECT id, 1, 'in_repair', notes, now() - interval '5 days'
FROM devices
WHERE status = 'in_repair';

INSERT INTO device_history (device_id, actor_id, action, details, created_at)
SELECT id, 1, 'retired', notes, now() - interval '30 days'
FROM devices
WHERE status = 'retired';
