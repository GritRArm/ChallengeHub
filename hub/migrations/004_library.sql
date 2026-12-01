-- Schema v4: the image library (hub/library.py, hub/api/library.py). Additive only. Rules D-49 ... D-58.

-- A teacher's own folder. An image can be in many folders; a folder never owns the image (D-52).
CREATE TABLE library_folders (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL UNIQUE,                        -- lower-cased name: two folders cannot differ only by case (D-50)
  created_by INTEGER, created_at TEXT NOT NULL);

CREATE TABLE library_folder_images (
  folder_id INTEGER NOT NULL REFERENCES library_folders(id) ON DELETE CASCADE,
  image_id INTEGER NOT NULL REFERENCES images(id),
  added_at TEXT NOT NULL, added_by INTEGER,
  PRIMARY KEY (folder_id, image_id));
CREATE INDEX library_folder_images_image ON library_folder_images(image_id);
