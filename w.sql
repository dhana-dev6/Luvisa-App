ALTER TABLE profiles RENAME TO profiles_old;

CREATE TABLE profiles (
    user_id INTEGER PRIMARY KEY,
    display_name TEXT DEFAULT 'User',
    avatar_path TEXT DEFAULT 'default_avatar.png',
    theme_color TEXT DEFAULT '#d87093',
    status_message TEXT DEFAULT 'Hey there! I’m using Luvisa 💗',
    FOREIGN KEY(user_id) REFERENCES users(id)
);

INSERT INTO profiles (user_id, display_name, avatar_path, theme_color, status_message)
SELECT user_id, display_name, avatar_path, theme_color, status_message FROM profiles_old;

DROP TABLE profiles_old;
