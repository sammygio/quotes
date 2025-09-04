import os
import logging
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from flask import Flask, render_template, request, flash, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from werkzeug.middleware.proxy_fix import ProxyFix

# Configure logging
logging.basicConfig(level=logging.DEBUG)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

# Create the app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "professional_services_secret")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Database configuration
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///bookings.db")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Email configuration
app.config["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", 587))
app.config["MAIL_USE_TLS"] = True
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD")

# Initialize database
db.init_app(app)

# Models
class Professional(db.Model):
    __tablename__ = 'professionals'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    availability_days = db.Column(db.Integer, default=1)
    icon = db.Column(db.String(50), default="fas fa-tools")
    color = db.Column(db.String(20), default="#3498db")
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    services = db.relationship('Service', backref='professional', lazy=True, cascade='all, delete-orphan')
    bookings = db.relationship('Booking', backref='professional', lazy=True)

    def __repr__(self):
        return f'<Professional {self.name}>'

class Service(db.Model):
    __tablename__ = 'services'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False, default=0.0)
    duration = db.Column(db.Integer, default=1)  # Duration in hours
    professional_id = db.Column(db.Integer, db.ForeignKey('professionals.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    booking_services = db.relationship('BookingService', backref='service', lazy=True)

    def __repr__(self):
        return f'<Service {self.name}>'

class Customer(db.Model):
    __tablename__ = 'customers'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    bookings = db.relationship('Booking', backref='customer', lazy=True)

    def __repr__(self):
        return f'<Customer {self.name}>'

class Booking(db.Model):
    __tablename__ = 'bookings'
    
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    professional_id = db.Column(db.Integer, db.ForeignKey('professionals.id'), nullable=False)
    booking_date = db.Column(db.Date, nullable=False)
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')  # pending, confirmed, completed, cancelled
    total_price = db.Column(db.Float, default=0.0)
    total_duration = db.Column(db.Integer, default=0)  # Total duration in hours
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    booking_services = db.relationship('BookingService', backref='booking', lazy=True, cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Booking {self.id}>'

class BookingService(db.Model):
    __tablename__ = 'booking_services'
    
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, nullable=False)  # Price per unit at time of booking
    total_price = db.Column(db.Float, nullable=False)  # Total price for quantity

    def __repr__(self):
        return f'<BookingService {self.booking_id}-{self.service_id}>'

def send_confirmation_email(customer_email, customer_name, professional_name, booking_date, services, booking_id, original_total=0, final_total=0, discount_percentage=0):
    """Send booking confirmation email"""
    try:
        username = app.config.get("MAIL_USERNAME")
        password = app.config.get("MAIL_PASSWORD")
        server_host = app.config.get("MAIL_SERVER", "smtp.gmail.com")
        server_port = int(app.config.get("MAIL_PORT", 587))
        use_tls = bool(app.config.get("MAIL_USE_TLS", True))

        if not username or not password:
            logging.warning("Email credentials not configured (MAIL_USERNAME or MAIL_PASSWORD missing)")
            return False

        msg = MIMEMultipart()
        msg['From'] = username
        msg['To'] = customer_email
        msg['Subject'] = f"Conferma Prenotazione #{booking_id} - {professional_name}"
        msg.add_header('Reply-To', username)

        services_list = ", ".join([s.name for s in services])
        
        # Discount information
        discount_info = ""
        if discount_percentage > 0:
            discount_info = f"""
                <div style="background-color: #ffe8e8; border-left: 4px solid #e74c3c; padding: 15px; margin: 20px 0;">
                    <h4 style="color: #e74c3c; margin-top: 0;">🎉 SCONTO APPLICATO!</h4>
                    <p style="margin: 5px 0;"><strong>Totale originale:</strong> €{original_total:.2f}</p>
                    <p style="margin: 5px 0;"><strong>Sconto ({discount_percentage}%):</strong> -€{original_total - final_total:.2f}</p>
                    <p style="margin: 5px 0; font-size: 1.2em;"><strong>Totale finale:</strong> €{final_total:.2f}</p>
                </div>
            """
        else:
            discount_info = f"""
                <div style="background-color: #f8f9fa; border-left: 4px solid #6c757d; padding: 15px; margin: 20px 0;">
                    <p style="margin: 0;"><strong>💰 Totale:</strong> €{final_total:.2f}</p>
                </div>
            """

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2c3e50; text-align: center;">✅ Conferma Prenotazione</h2>
                <p>Gentile <strong>{customer_name}</strong>,</p>
                <p>La sua prenotazione è stata <strong style="color: #27ae60;">confermata con successo!</strong></p>
                <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0; color: white;">📋 DETTAGLI PRENOTAZIONE:</h3>
                    <ul style="list-style: none; padding: 0;">
                        <li style="margin: 10px 0;"><strong>🆔 ID Prenotazione:</strong> #{booking_id}</li>
                        <li style="margin: 10px 0;"><strong>👨‍🔧 Professionista:</strong> {professional_name}</li>
                        <li style="margin: 10px 0;"><strong>📅 Data:</strong> {booking_date.strftime('%d/%m/%Y')}</li>
                        <li style="margin: 10px 0;"><strong>🛠️ Servizi:</strong> {services_list}</li>
                    </ul>
                </div>
                {discount_info}
                <div style="background-color: #e8f5e8; border-left: 4px solid #27ae60; padding: 15px; margin: 20px 0;">
                    <p style="margin: 0;"><strong>📞 Prossimi passi:</strong><br>
                    Il professionista la contatterà entro 24 ore per confermare l'orario esatto dell'intervento.</p>
                </div>
                <p style="text-align: center; margin-top: 30px;">
                    Grazie per aver scelto i nostri servizi!<br>
                    <strong style="color: #2c3e50;">🏠 Team QUOTES</strong>
                </p>
            </div>
        </body>
        </html>
        """
        msg.attach(MIMEText(body, 'html', 'utf-8'))

        # SMTP connection with TLS/SSL handling
        if server_port == 465:
            # SSL
            with smtplib.SMTP_SSL(server_host, server_port, timeout=15) as server:
                server.login(username, password)
                server.sendmail(username, [customer_email], msg.as_string())
        else:
            # STARTTLS (typical: 587)
            with smtplib.SMTP(server_host, server_port, timeout=15) as server:
                server.ehlo()
                if use_tls:
                    server.starttls()
                    server.ehlo()
                server.login(username, password)
                server.sendmail(username, [customer_email], msg.as_string())

        logging.info(f"Confirmation email sent to {customer_email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        logging.error(f"SMTP auth error: {e}")
        return False
    except smtplib.SMTPException as e:
        logging.error(f"SMTP error: {e}")
        return False
    except Exception as e:
        logging.error(f"Error sending email: {e}")
        return False

def send_test_notification_email(customer_name, professional_name, booking_date, services, booking_id, total_price, total_duration):
    """Send test notification email"""
    try:
        services_list = ", ".join([s.name for s in services])
        
        logging.info(f"[SIMULAZIONE EMAIL] - Nuova prestazione assegnata:")
        logging.info(f"Cliente: {customer_name}")
        logging.info(f"Professionista: {professional_name}")
        logging.info(f"Data: {booking_date.strftime('%d/%m/%Y')}")
        logging.info(f"Servizi: {services_list}")
        logging.info(f"Durata: {total_duration} ore")
        logging.info(f"Costo: €{total_price:.2f}")
        
        return True
    except Exception as e:
        logging.error(f"Error in test notification: {e}")
        return False

# Routes
@app.route('/')
def index():
    """Home page"""
    professionals = Professional.query.all()
    return render_template('index.html', professionals=professionals)

@app.route('/professionals')
def professionals():
    """List all professionals"""
    professionals_list = Professional.query.all()
    return render_template('professionals.html', professionals=professionals_list)

@app.route('/professional/<int:professional_id>')
def professional_detail(professional_id):
    """Show professional details and services"""
    professional = Professional.query.get_or_404(professional_id)
    services = Service.query.filter_by(professional_id=professional_id).all()
    return render_template('professional_detail.html', professional=professional, services=services)

@app.route('/booking/<int:professional_id>', methods=['GET', 'POST'])
def booking(professional_id):
    """Booking form"""
    professional = Professional.query.get_or_404(professional_id)
    services = Service.query.filter_by(professional_id=professional_id).all()
    
    # Calculate minimum date (tomorrow)
    min_date = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    
    if request.method == 'POST':
        try:
            # Get customer information
            customer_name = request.form.get('customer_name')
            customer_email = request.form.get('customer_email')
            customer_phone = request.form.get('customer_phone')
            customer_address = request.form.get('customer_address')
            booking_date_str = request.form.get('booking_date')
            notes = request.form.get('notes', '')
            
            # Validate required fields
            if not all([customer_name, customer_email, booking_date_str]):
                flash('Tutti i campi obbligatori devono essere compilati.', 'error')
                return render_template('booking.html', professional=professional, services=services)
            
            # Parse booking date
            booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d').date()
            
            # Check if date is in the future
            if booking_date <= datetime.now().date():
                flash('La data di prenotazione deve essere futura.', 'error')
                return render_template('booking.html', professional=professional, services=services)
            
            # Create or get customer
            customer = Customer.query.filter_by(email=customer_email).first()
            if not customer:
                customer = Customer(
                    name=customer_name,
                    email=customer_email,
                    phone=customer_phone,
                    address=customer_address
                )
                db.session.add(customer)
                db.session.flush()
            
            # Get selected services from checkboxes
            selected_services = []
            total_price = 0.0
            total_duration = 0
            
            for service in services:
                service_key = f'service_{service.id}'
                if request.form.get(service_key):  # Checkbox is checked
                    selected_services.append({
                        'service': service,
                        'quantity': 1,  # Always 1 for checkbox selection
                        'unit_price': service.price,
                        'total_price': service.price
                    })
                    total_price += service.price
                    total_duration += service.duration
            
            if not selected_services:
                flash('Seleziona almeno un servizio.', 'error')
                return render_template('booking.html', professional=professional, services=services, min_date=min_date)
            
            # Apply automatic discount based on number of services
            original_total = total_price
            service_count = len(selected_services)
            discount_percentage = 0
            
            if service_count >= 4:
                discount_percentage = 15
            elif service_count >= 3:
                discount_percentage = 10
            elif service_count >= 2:
                discount_percentage = 5
            
            if discount_percentage > 0:
                total_price = total_price * (1 - discount_percentage / 100)
            
            # Create booking
            booking_record = Booking(
                customer_id=customer.id,
                professional_id=professional_id,
                booking_date=booking_date,
                notes=notes,
                status='pending',
                total_price=total_price,
                total_duration=total_duration
            )
            db.session.add(booking_record)
            db.session.flush()
            
            # Create booking services
            for selected_service in selected_services:
                booking_service = BookingService(
                    booking_id=booking_record.id,
                    service_id=selected_service['service'].id,
                    quantity=selected_service['quantity'],
                    unit_price=selected_service['unit_price'],
                    total_price=selected_service['total_price']
                )
                db.session.add(booking_service)
            
            db.session.commit()
            
            # Send confirmation email
            service_objects = [s['service'] for s in selected_services]
            email_sent = send_confirmation_email(
                customer_email, customer_name, professional.name,
                booking_date, service_objects, booking_record.id,
                original_total, total_price, discount_percentage
            )
            
            # Send notification to professional (simulated)
            send_test_notification_email(
                customer_name, professional.name, booking_date,
                service_objects, booking_record.id, total_price, total_duration
            )
            
            if email_sent:
                flash('Prenotazione confermata! Ti abbiamo inviato una email di conferma.', 'success')
            else:
                flash('Prenotazione confermata! (Email di conferma non inviata - verifica la configurazione)', 'warning')
            
            return redirect(url_for('booking_confirmation', booking_id=booking_record.id))
            
        except ValueError as e:
            flash('Formato data non valido. Usa il formato YYYY-MM-DD.', 'error')
            return render_template('booking.html', professional=professional, services=services)
        except Exception as e:
            logging.error(f"Error creating booking: {e}")
            db.session.rollback()
            flash('Errore durante la creazione della prenotazione. Riprova.', 'error')
            return render_template('booking.html', professional=professional, services=services, min_date=min_date)
    
    return render_template('booking.html', professional=professional, services=services, min_date=min_date)

@app.route('/booking_confirmation/<int:booking_id>')
def booking_confirmation(booking_id):
    """Show booking confirmation"""
    booking_record = Booking.query.get_or_404(booking_id)
    return render_template('booking_confirmation.html', booking=booking_record)

@app.route('/dashboard')
def dashboard():
    """Admin dashboard"""
    total_bookings = Booking.query.count()
    pending_bookings = Booking.query.filter_by(status='pending').count()
    confirmed_bookings = Booking.query.filter_by(status='confirmed').count()
    completed_bookings = Booking.query.filter_by(status='completed').count()
    
    recent_bookings = Booking.query.order_by(Booking.created_at.desc()).limit(10).all()
    
    stats = {
        'total_bookings': total_bookings,
        'pending_bookings': pending_bookings,
        'confirmed_bookings': confirmed_bookings,
        'completed_bookings': completed_bookings
    }
    
    return render_template('dashboard.html', stats=stats, recent_bookings=recent_bookings)

@app.route('/manage_professionals')
def manage_professionals():
    """Manage professionals and services"""
    professionals_list = Professional.query.all()
    return render_template('manage_professionals.html', professionals=professionals_list)

@app.route('/update_booking_status', methods=['POST'])
def update_booking_status():
    """Update booking status"""
    booking_id = request.form.get('booking_id', type=int)
    new_status = request.form.get('status')
    
    if not booking_id or not new_status:
        flash('Parametri mancanti.', 'error')
        return redirect(url_for('dashboard'))
    
    booking_record = Booking.query.get_or_404(booking_id)
    booking_record.status = new_status
    db.session.commit()
    
    flash(f'Stato prenotazione #{booking_id} aggiornato a: {new_status}', 'success')
    return redirect(url_for('dashboard'))

@app.route('/sviluppatori')
def developers():
    """Developers page"""
    developers_list = [
        {"name": "Samanta Cekaj", "role": "Frontend Developer"},
        {"name": "Michele Fabbroni", "role": "Backend Developer"},
        {"name": "Gabriele Madeo", "role": "Full Stack Developer"},
        {"name": "Silvia Rughi", "role": "UI/UX Designer"},
        {"name": "Niccolo Zenel", "role": "System Architect"}
    ]
    return render_template('developers.html', developers=developers_list)

# Initialize database
with app.app_context():
    db.create_all()
    
    # Add sample data if database is empty
    if Professional.query.count() == 0:
        # Add sample professionals
        electrician = Professional(
            name="Marco Rossi - Elettricista",
            description="Specializzato in impianti elettrici civili e industriali",
            icon="fas fa-bolt",
            color="#f39c12",
            availability_days=7
        )
        
        plumber = Professional(
            name="Giuseppe Bianchi - Idraulico",
            description="Riparazione e installazione impianti idraulici",
            icon="fas fa-wrench",
            color="#3498db",
            availability_days=5
        )
        
        gardener = Professional(
            name="Laura Verdi - Giardiniere",
            description="Progettazione e manutenzione giardini e spazi verdi",
            icon="fas fa-seedling",
            color="#27ae60",
            availability_days=6
        )
        
        painter = Professional(
            name="Andrea Colori - Pittore",
            description="Imbiancatura e decorazione di interni ed esterni",
            icon="fas fa-paint-brush",
            color="#9b59b6",
            availability_days=6
        )
        
        mason = Professional(
            name="Roberto Pietra - Muratore",
            description="Costruzioni e ristrutturazioni edili",
            icon="fas fa-hammer",
            color="#e67e22",
            availability_days=5
        )
        
        carpenter = Professional(
            name="Francesco Legno - Falegname",
            description="Realizzazione e riparazione mobili su misura",
            icon="fas fa-tools",
            color="#8b4513",
            availability_days=5
        )
        
        locksmith = Professional(
            name="Antonio Ferro - Fabbro",
            description="Riparazione serrature e lavorazioni metalliche",
            icon="fas fa-key",
            color="#6c757d",
            availability_days=6
        )
        
        heating_plumber = Professional(
            name="Carlo Calore - Termo Idraulico",
            description="Installazione e manutenzione impianti di riscaldamento",
            icon="fas fa-fire",
            color="#dc3545",
            availability_days=7
        )
        
        db.session.add(electrician)
        db.session.add(plumber)
        db.session.add(gardener)
        db.session.add(painter)
        db.session.add(mason)
        db.session.add(carpenter)
        db.session.add(locksmith)
        db.session.add(heating_plumber)
        db.session.flush()
        
        # Add sample services
        services = [
            # Elettricista
            Service(name="Riparazione presa elettrica", price=45.0, duration=1, professional_id=electrician.id),
            Service(name="Installazione lampadario", price=80.0, duration=2, professional_id=electrician.id),
            Service(name="Quadro elettrico", price=250.0, duration=4, professional_id=electrician.id),
            Service(name="Installazione interruttori", price=35.0, duration=1, professional_id=electrician.id),
            Service(name="Riparazione corto circuito", price=120.0, duration=3, professional_id=electrician.id),
            Service(name="Installazione impianto elettrico", price=800.0, duration=12, professional_id=electrician.id),
            Service(name="Messa a terra impianto", price=180.0, duration=3, professional_id=electrician.id),
            Service(name="Installazione videocitofono", price=150.0, duration=2, professional_id=electrician.id),
            # Idraulico
            Service(name="Riparazione rubinetto", price=35.0, duration=1, professional_id=plumber.id),
            Service(name="Sostituzione WC", price=120.0, duration=3, professional_id=plumber.id),
            Service(name="Spurgo scarichi", price=75.0, duration=2, professional_id=plumber.id),
            Service(name="Riparazione perdita acqua", price=60.0, duration=2, professional_id=plumber.id),
            Service(name="Installazione lavastoviglie", price=90.0, duration=2, professional_id=plumber.id),
            Service(name="Sostituzione boiler", price=300.0, duration=4, professional_id=plumber.id),
            Service(name="Installazione doccia", price=200.0, duration=5, professional_id=plumber.id),
            Service(name="Riparazione tubo rotto", price=80.0, duration=2, professional_id=plumber.id),
            # Giardiniere
            Service(name="Potatura piante", price=50.0, duration=2, professional_id=gardener.id),
            Service(name="Progettazione giardino", price=150.0, duration=3, professional_id=gardener.id),
            Service(name="Manutenzione prato", price=40.0, duration=1, professional_id=gardener.id),
            Service(name="Piantumazione alberi", price=80.0, duration=3, professional_id=gardener.id),
            Service(name="Installazione impianto irrigazione", price=300.0, duration=6, professional_id=gardener.id),
            Service(name="Pulizia giardino", price=60.0, duration=2, professional_id=gardener.id),
            Service(name="Trapianto piante", price=45.0, duration=2, professional_id=gardener.id),
            Service(name="Realizzazione aiuole", price=120.0, duration=4, professional_id=gardener.id),
            # Pittore
            Service(name="Imbiancatura appartamento", price=300.0, duration=8, professional_id=painter.id),
            Service(name="Verniciatura porte", price=80.0, duration=2, professional_id=painter.id),
            Service(name="Decorazione parete", price=120.0, duration=3, professional_id=painter.id),
            Service(name="Pittura esterni casa", price=500.0, duration=10, professional_id=painter.id),
            Service(name="Rimozione carta da parati", price=90.0, duration=3, professional_id=painter.id),
            Service(name="Verniciatura persiane", price=100.0, duration=2, professional_id=painter.id),
            Service(name="Pittura anticondensa", price=150.0, duration=4, professional_id=painter.id),
            Service(name="Restauro affreschi", price=400.0, duration=8, professional_id=painter.id),
            # Muratore
            Service(name="Rifacimento bagno", price=800.0, duration=16, professional_id=mason.id),
            Service(name="Riparazione crepe muro", price=200.0, duration=4, professional_id=mason.id),
            Service(name="Posa piastrelle", price=150.0, duration=6, professional_id=mason.id),
            Service(name="Costruzione muro divisorio", price=350.0, duration=8, professional_id=mason.id),
            Service(name="Isolamento termico", price=400.0, duration=10, professional_id=mason.id),
            Service(name="Rifacimento intonaco", price=180.0, duration=5, professional_id=mason.id),
            Service(name="Realizzazione controsoffitto", price=250.0, duration=6, professional_id=mason.id),
            Service(name="Riparazione balcone", price=300.0, duration=7, professional_id=mason.id),
            # Falegname
            Service(name="Mobile su misura", price=400.0, duration=8, professional_id=carpenter.id),
            Service(name="Riparazione finestra", price=80.0, duration=2, professional_id=carpenter.id),
            Service(name="Installazione armadio", price=200.0, duration=4, professional_id=carpenter.id),
            Service(name="Restauro mobili antichi", price=250.0, duration=6, professional_id=carpenter.id),
            Service(name="Installazione parquet", price=350.0, duration=8, professional_id=carpenter.id),
            Service(name="Creazione libreria", price=300.0, duration=6, professional_id=carpenter.id),
            Service(name="Riparazione porte", price=90.0, duration=2, professional_id=carpenter.id),
            Service(name="Installazione cucina", price=500.0, duration=10, professional_id=carpenter.id),
            # Fabbro
            Service(name="Riparazione serrature", price=60.0, duration=1, professional_id=locksmith.id),
            Service(name="Installazione cancello", price=400.0, duration=6, professional_id=locksmith.id),
            Service(name="Duplicazione chiavi", price=15.0, duration=1, professional_id=locksmith.id),
            Service(name="Apertura porta bloccata", price=80.0, duration=1, professional_id=locksmith.id),
            Service(name="Installazione grate sicurezza", price=300.0, duration=4, professional_id=locksmith.id),
            Service(name="Riparazione inferriate", price=120.0, duration=3, professional_id=locksmith.id),
            Service(name="Sostituzione serratura blindata", price=200.0, duration=2, professional_id=locksmith.id),
            Service(name="Installazione porte blindate", price=600.0, duration=6, professional_id=locksmith.id),
            # Termo-Idraulico
            Service(name="Installazione caldaia", price=600.0, duration=6, professional_id=heating_plumber.id),
            Service(name="Riparazione termosifoni", price=100.0, duration=2, professional_id=heating_plumber.id),
            Service(name="Manutenzione impianto riscaldamento", price=150.0, duration=3, professional_id=heating_plumber.id),
            Service(name="Installazione condizionatore", price=400.0, duration=4, professional_id=heating_plumber.id),
            Service(name="Pulizia caldaia", price=80.0, duration=2, professional_id=heating_plumber.id),
            Service(name="Sostituzione valvole termosifoni", price=120.0, duration=3, professional_id=heating_plumber.id),
            Service(name="Installazione pompa di calore", price=800.0, duration=8, professional_id=heating_plumber.id),
            Service(name="Controllo fumi caldaia", price=60.0, duration=1, professional_id=heating_plumber.id),
        ]
        
        for service in services:
            db.session.add(service)
        
        db.session.commit()
        logging.info("Sample data added to database")
