import os
from google.cloud import storage
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from tiktok_uploader.upload import upload_video

# Noms de tes buckets (Always Free Tier : us-central1)
BUCKET_TODO = "todo_tikyou"
BUCKET_DONE = "done_tikyou"

def get_oldest_content():
    """Récupère la vidéo la plus ancienne et son fichier .txt associé."""
    client = storage.Client.from_service_account_json('gcp_key.json')
    bucket_todo = client.bucket(BUCKET_TODO)
    
    # Liste et tri par date de création
    blobs = list(client.list_blobs(BUCKET_TODO))
    videos = [b for b in blobs if b.name.lower().endswith('.mp4')]
    
    if not videos:
        print("Aucune vidéo .mp4 trouvée dans le bucket todo.")
        return None, None, None, None

    videos.sort(key=lambda x: x.time_created)
    target_video = videos[0]
    
    # Recherche du fichier .txt portant le même nom
    base_name = target_video.name.rsplit('.', 1)[0]
    meta_blob = bucket_todo.blob(f"{base_name}.txt")
    
    title, desc = "Sans Titre", ""
    if meta_blob.exists():
        raw_text = meta_blob.download_as_text().split('\n', 1)
        title = raw_text[0].strip()
        desc = raw_text[1].strip() if len(raw_text) > 1 else ""
        
    return target_video, meta_blob, title, desc

def yt_publish(path, title, desc):
    """Gère l'upload vers YouTube Shorts."""
    creds = Credentials.from_authorized_user_file('token.json')
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    
    service = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": f"{desc}\n#shorts",
            "categoryId": "22"
        },
        "status": {"privacyStatus": "public"}
    }
    media = MediaFileUpload(path, chunksize=-1, resumable=True)
    service.videos().insert(part="snippet,status", body=body, media_body=media).execute()

def main():
    video_blob, meta_blob, title, desc = get_oldest_content()
    if not video_blob:
        return
    
    tmp_file = video_blob.name.split('/')[-1]
    video_blob.download_to_filename(tmp_file)
    
    print(f"Démarrage de l'upload pour : {title}")

    try:
        # 1. Publication YouTube
        print("Upload YouTube en cours...")
        yt_publish(tmp_file, title, desc)
        
        # 2. Publication TikTok
        print("Upload TikTok en cours...")
        upload_video(tmp_file, description=f"{title}\n{desc}", cookies='cookies.json')
        
        # 3. Archivage vers le bucket DONE
        client = storage.Client.from_service_account_json('gcp_key.json')
        done_bucket = client.bucket(BUCKET_DONE)
        todo_bucket = client.bucket(BUCKET_TODO)
        
        print("Archivage des fichiers...")
        todo_bucket.copy_blob(video_blob, done_bucket, video_blob.name)
        video_blob.delete()
        
        if meta_blob and meta_blob.exists():
            todo_bucket.copy_blob(meta_blob, done_bucket, meta_blob.name)
            meta_blob.delete()
            
        print("Opération terminée avec succès.")
            
    except Exception as e:
        print(f"Erreur durant le processus : {e}")
    finally:
        if os.path.exists(tmp_file):
            os.remove(tmp_file)

if __name__ == "__main__":
    main()
