import os
import paramiko
import urllib.parse
from bot.config.settings import settings

class YabookDownloaderService:
    def __init__(self):
        self.host = settings.server_ip
        self.username = "root"
        self.password = settings.ssh_password
        self.remote_books_dir = "/opt/yabook/MyBooks"

    def download_book(self, url: str) -> str:
        """Connect to the server over SSH, run the Docker command, and return the file URL."""
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        try:
            ssh.connect(hostname=self.host, username=self.username, password=self.password)
            
            # Run the downloader in the remote /opt/yabook directory.
            command = f"docker run --rm -v /opt/yabook:/app yabook_img --min_bitrate {url}"
            
            stdin, stdout, stderr = ssh.exec_command(command)
            exit_status = stdout.channel.recv_exit_status()
            
            if exit_status != 0:
                error_msg = stderr.read().decode('utf-8')
                raise Exception(f"Remote downloader error: {error_msg}")
            
            # Find the name of the most recently created M4B file on the server.
            find_cmd = f"ls -t {self.remote_books_dir}/*.m4b | head -n 1"
            _, file_stdout, _ = ssh.exec_command(find_cmd)
            remote_file_path = file_stdout.read().decode('utf-8').strip()
            
            if not remote_file_path:
                raise FileNotFoundError("The downloaded .m4b book file was not found on the server.")
                
            filename = os.path.basename(remote_file_path)
            encoded_filename = urllib.parse.quote(filename)
            
            return f"http://{self.host}:{settings.web_port}/{encoded_filename}"
            
        finally:
            ssh.close()
