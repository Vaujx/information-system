"""
Email Service Module
Handles password recovery emails and OTP verification
"""

import os
import random
import string
from datetime import datetime, timedelta
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import config

# Get config based on environment
env = os.getenv('FLASK_ENV', 'development')
app_config = config.get(env, 'default')

class EmailService:
    """Handle email sending and OTP management"""
    
    def __init__(self, mail_config):
        self.mail_server = mail_config.get('MAIL_SERVER')
        self.mail_port = mail_config.get('MAIL_PORT', 587)
        self.mail_use_tls = mail_config.get('MAIL_USE_TLS', True)
        self.mail_username = mail_config.get('MAIL_USERNAME')
        self.mail_password = mail_config.get('MAIL_PASSWORD')
        self.mail_sender = mail_config.get('MAIL_DEFAULT_SENDER', 'botolan-mps@gmail.com')
        self.otp_expiry = mail_config.get('OTP_EXPIRY', 300)
        self.otp_storage = {}  # In-memory storage for OTPs
    
    def generate_otp(self, length=6):
        """Generate a random 6-digit OTP"""
        return ''.join(random.choices(string.digits, k=length))
    
    def create_otp(self, email):
        """Create and store OTP for email"""
        otp = self.generate_otp()
        expiry_time = datetime.now() + timedelta(seconds=self.otp_expiry)
        
        self.otp_storage[email] = {
            'otp': otp,
            'expiry': expiry_time,
            'attempts': 0
        }
        
        return otp
    
    def verify_otp(self, email, otp):
        """Verify OTP for email"""
        if email not in self.otp_storage:
            return False, 'OTP not found for this email'
        
        stored_data = self.otp_storage[email]
        
        # Check expiry
        if datetime.now() > stored_data['expiry']:
            del self.otp_storage[email]
            return False, 'OTP has expired'
        
        # Check attempts (max 5 attempts)
        if stored_data['attempts'] >= 5:
            del self.otp_storage[email]
            return False, 'Too many attempts. Request a new OTP'
        
        # Verify OTP
        if stored_data['otp'] == otp:
            del self.otp_storage[email]
            return True, 'OTP verified successfully'
        else:
            stored_data['attempts'] += 1
            return False, 'Invalid OTP'
    
    def send_otp_email(self, recipient_email, otp):
        """Send OTP to email"""
        try:
            if not self.mail_username or not self.mail_password:
                print("[WARNING] Email service not configured. Configure MAIL_USERNAME and MAIL_PASSWORD")
                return False, 'Email service not configured'
            
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = 'Botolan MPS - Password Reset OTP'
            msg['From'] = self.mail_sender
            msg['To'] = recipient_email
            
            # Plain text version
            text = f"""
Botolan MPS - Password Reset Request

Your One-Time Password (OTP) is: {otp}

This OTP is valid for 5 minutes.

If you did not request a password reset, please ignore this email.

Botolan Municipal Police Station
Information Management System
            """
            
            # HTML version
            html = f"""
<html>
  <body style="font-family: Arial, sans-serif; color: #333;">
    <div style="max-width: 600px; margin: 0 auto; padding: 20px; background: #f5f5f5; border-radius: 5px;">
      <h2 style="color: #0066CC;">Botolan MPS - Password Reset</h2>
      <p>Your One-Time Password (OTP) for password reset is:</p>
      <div style="background: white; padding: 20px; text-align: center; margin: 20px 0; border-radius: 5px;">
        <h1 style="color: #0066CC; letter-spacing: 5px; font-family: monospace;">{otp}</h1>
      </div>
      <p><strong>Valid for 5 minutes only</strong></p>
      <p>If you did not request a password reset, please ignore this email or contact your system administrator.</p>
      <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
      <p style="font-size: 12px; color: #666;">
        Botolan Municipal Police Station<br>
        Information Management System
      </p>
    </div>
  </body>
</html>
            """
            
            part1 = MIMEText(text, 'plain')
            part2 = MIMEText(html, 'html')
            msg.attach(part1)
            msg.attach(part2)
            
            # Send email
            server = smtplib.SMTP(self.mail_server, self.mail_port)
            if self.mail_use_tls:
                server.starttls()
            server.login(self.mail_username, self.mail_password)
            server.sendmail(self.mail_sender, recipient_email, msg.as_string())
            server.quit()
            
            return True, 'OTP sent successfully'
        
        except smtplib.SMTPAuthenticationError:
            return False, 'Email authentication failed. Check MAIL_USERNAME and MAIL_PASSWORD'
        except smtplib.SMTPException as e:
            return False, f'SMTP error: {str(e)}'
        except Exception as e:
            return False, f'Error sending email: {str(e)}'
    
    def send_password_change_notification(self, recipient_email):
        """Send notification that password was changed"""
        try:
            if not self.mail_username or not self.mail_password:
                return False, 'Email service not configured'
            
            msg = MIMEMultipart('alternative')
            msg['Subject'] = 'Botolan MPS - Password Changed Notification'
            msg['From'] = self.mail_sender
            msg['To'] = recipient_email
            
            text = f"""
Botolan MPS - Password Changed

Your password has been successfully changed.

If you did not make this change, please contact your system administrator immediately.

Botolan Municipal Police Station
Information Management System
            """
            
            html = f"""
<html>
  <body style="font-family: Arial, sans-serif; color: #333;">
    <div style="max-width: 600px; margin: 0 auto; padding: 20px; background: #f5f5f5; border-radius: 5px;">
      <h2 style="color: #0066CC;">Botolan MPS - Password Changed</h2>
      <p style="color: green;">Your password has been successfully changed.</p>
      <p style="background: #fff3cd; padding: 15px; border-radius: 5px; color: #856404;">
        <strong>⚠ Security Notice:</strong> If you did not make this change, please contact your system administrator immediately.
      </p>
      <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
      <p style="font-size: 12px; color: #666;">
        Botolan Municipal Police Station<br>
        Information Management System
      </p>
    </div>
  </body>
</html>
            """
            
            part1 = MIMEText(text, 'plain')
            part2 = MIMEText(html, 'html')
            msg.attach(part1)
            msg.attach(part2)
            
            server = smtplib.SMTP(self.mail_server, self.mail_port)
            if self.mail_use_tls:
                server.starttls()
            server.login(self.mail_username, self.mail_password)
            server.sendmail(self.mail_sender, recipient_email, msg.as_string())
            server.quit()
            
            return True, 'Notification sent'
        except Exception as e:
            return False, f'Error: {str(e)}'

# Initialize email service
email_service = EmailService({
    'MAIL_SERVER': os.getenv('MAIL_SERVER', 'smtp.gmail.com'),
    'MAIL_PORT': int(os.getenv('MAIL_PORT', 587)),
    'MAIL_USE_TLS': os.getenv('MAIL_USE_TLS', True),
    'MAIL_USERNAME': os.getenv('MAIL_USERNAME', ''),
    'MAIL_PASSWORD': os.getenv('MAIL_PASSWORD', ''),
    'MAIL_DEFAULT_SENDER': os.getenv('MAIL_DEFAULT_SENDER', 'botolan-mps@gmail.com'),
    'OTP_EXPIRY': 300
})
