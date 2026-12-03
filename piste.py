from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3
import os

folder = "./downloads/tarab"   # <-- ton dossier
album_name = "tarab"
artist_name = "tarab"

for file in os.listdir(folder):
    if file.lower().endswith(".mp3"):
        path = os.path.join(folder, file)

        # Vérifier / créer les tags ID3
        try:
            audio = EasyID3(path)
        except Exception:
            # Le fichier n'a pas de header ID3 → on en crée un
            id3 = ID3()
            id3.save(path)
            audio = EasyID3(path)

        # Modifier les tags
        audio["album"] = album_name
        audio["artist"] = artist_name
        audio.save()

        print(f"Tags mis à jour : {file}")
# dossier parent contenant tous les albums (chaque sous-dossier = 1 album)
parent_folder = "./downloads/tarab"

# boucle sur chaque sous-dossier (chaque album)
for album_folder in os.listdir(parent_folder):
    album_path = os.path.join(parent_folder, album_folder)
    if not os.path.isdir(album_path):
        continue  # ignorer les fichiers non-dossier

    # album = nom du dossier
    album_name = album_folder

    for file in os.listdir(album_path):
        if file.lower().endswith(".mp3"):
            path = os.path.join(album_path, file)

            # créer ID3 si nécessaire
            try:
                audio = EasyID3(path)
            except Exception:
                id3 = ID3()
                id3.save(path)
                audio = EasyID3(path)

            # appliquer le tag album
            audio["album"] = album_name
            audio.save()

            print(f"{file} → album : {album_name}")
