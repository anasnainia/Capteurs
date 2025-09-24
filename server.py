from flask import Flask, request, jsonify
from flask_cors import CORS
import time, sqlite3
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Dict, Optional

app = Flask(__name__)
CORS(app)

# ===== BASE DE DONNÉES =====
def init_db():
    conn = sqlite3.connect('jardin_intelligent.db')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS readings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts INTEGER NOT NULL,
        soil_humidity INTEGER,
        soil_temp REAL,
        air_temp REAL,
        light_lux REAL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    conn.execute('''
    CREATE TABLE IF NOT EXISTS alertes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL,
        urgence TEXT NOT NULL,
        message TEXT NOT NULL,
        action TEXT NOT NULL,
        culture TEXT,
        active BOOLEAN DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    
    conn.execute('''
    CREATE TABLE IF NOT EXISTS cultures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        variete TEXT,
        date_plantation DATE,
        zone TEXT,
        active BOOLEAN DEFAULT 1
    )
    ''')
    
    conn.commit()
    conn.close()

# ===== MODÈLES DE DONNÉES =====
@dataclass
class MesureCapteur:
    soil_humidity: int
    soil_temp: float
    air_temp: Optional[float] = None
    light_lux: Optional[float] = None
    timestamp: int = None

@dataclass
class Alerte:
    type: str
    urgence: str  # critique, haute, moyenne, basse
    message: str
    action: str
    culture: str = "general"
    icon: str = "info"

@dataclass
class Recommandation:
    titre: str
    description: str
    priorite: str
    culture: str
    type_action: str  # arrosage, surveillance, plantation, etc.

# ===== BASE DE CONNAISSANCES =====
class BaseConnaissances:
    @staticmethod
    def get_seuils_cultures():
        return {
            'tomate': {
                'humidite_sol': {'min': 60, 'max': 80, 'critique': 30},
                'temp_sol': {'min': 18, 'max': 25, 'critique_bas': 10, 'critique_haut': 35},
                'maladies': ['mildiou', 'alternariose', 'botrytis'],
                'arrosage_conseils': "Arroser au pied, éviter les feuilles",
                'saison': ['printemps', 'ete']
            },
            'salade': {
                'humidite_sol': {'min': 70, 'max': 85, 'critique': 40},
                'temp_sol': {'min': 12, 'max': 20, 'critique_bas': 5, 'critique_haut': 25},
                'maladies': ['pourriture_collet', 'pucerons'],
                'arrosage_conseils': "Arrosage régulier mais modéré",
                'saison': ['printemps', 'automne']
            },
            'radis': {
                'humidite_sol': {'min': 60, 'max': 75, 'critique': 35},
                'temp_sol': {'min': 8, 'max': 18, 'critique_bas': 2, 'critique_haut': 22},
                'maladies': ['altise', 'hernie_chou'],
                'arrosage_conseils': "Maintenir fraîcheur constante",
                'saison': ['printemps', 'automne']
            },
            'general': {
                'humidite_sol': {'min': 50, 'max': 80, 'critique': 25},
                'temp_sol': {'min': 15, 'max': 25, 'critique_bas': 8, 'critique_haut': 30},
                'maladies': [],
                'arrosage_conseils': "Adapter selon la culture",
                'saison': ['printemps', 'ete', 'automne']
            }
        }
    
    @staticmethod
    def get_conseils_saisonniers():
        return {
            'printemps': [
                "Préparer les semis sous abri",
                "Surveiller les gelées tardives",
                "Commencer les plantations après les Saints de Glace"
            ],
            'ete': [
                "Arroser tôt le matin ou le soir",
                "Pailler pour conserver l'humidité",
                "Surveiller les signes de stress hydrique"
            ],
            'automne': [
                "Récolter avant les gelées",
                "Préparer le sol pour l'hiver",
                "Planter les légumes d'hiver"
            ],
            'hiver': [
                "Protéger du gel avec des voiles",
                "Planifier les cultures de printemps",
                "Entretenir les outils"
            ]
        }

# ===== MOTEUR D'INTELLIGENCE =====
class MoteurIntelligence:
    def __init__(self):
        self.base_connaissance = BaseConnaissances()
        self.seuils = self.base_connaissance.get_seuils_cultures()
    
    def analyser_conditions(self, mesure: MesureCapteur, cultures_actives: List[str] = None) -> Dict:
        """Analyse les conditions et génère alertes + recommandations"""
        if not cultures_actives:
            cultures_actives = ['general']
        
        alertes = []
        recommandations = []
        
        for culture in cultures_actives:
            if culture not in self.seuils:
                culture = 'general'
            
            seuil = self.seuils[culture]
            
            # === ANALYSE HUMIDITÉ SOL ===
            if mesure.soil_humidity < seuil['humidite_sol']['critique']:
                alertes.append(Alerte(
                    type='arrosage',
                    urgence='critique',
                    message=f"Sol très sec ({mesure.soil_humidity}%) - Risque de stress hydrique",
                    action=f"Arroser immédiatement. {seuil.get('arrosage_conseils', '')}",
                    culture=culture,
                    icon='droplets'
                ))
            elif mesure.soil_humidity < seuil['humidite_sol']['min']:
                alertes.append(Alerte(
                    type='arrosage',
                    urgence='haute',
                    message=f"Sol sec ({mesure.soil_humidity}%) - Arrosage recommandé",
                    action=f"Arroser dans les prochaines heures. {seuil.get('arrosage_conseils', '')}",
                    culture=culture,
                    icon='droplets'
                ))
            elif mesure.soil_humidity > seuil['humidite_sol']['max']:
                alertes.append(Alerte(
                    type='exces_eau',
                    urgence='moyenne',
                    message=f"Sol très humide ({mesure.soil_humidity}%) - Risque de pourriture",
                    action="Éviter l'arrosage, améliorer le drainage si nécessaire",
                    culture=culture,
                    icon='alert-triangle'
                ))
            
            # === ANALYSE TEMPÉRATURE SOL ===
            if mesure.soil_temp < seuil['temp_sol']['critique_bas']:
                alertes.append(Alerte(
                    type='temperature',
                    urgence='critique',
                    message=f"Sol très froid ({mesure.soil_temp}°C) - Risque de gel",
                    action="Protéger avec paillis ou voile d'hivernage",
                    culture=culture,
                    icon='thermometer'
                ))
            elif mesure.soil_temp > seuil['temp_sol']['critique_haut']:
                alertes.append(Alerte(
                    type='temperature',
                    urgence='haute',
                    message=f"Sol très chaud ({mesure.soil_temp}°C) - Stress thermique",
                    action="Augmenter le paillage, arroser plus fréquemment",
                    culture=culture,
                    icon='thermometer'
                ))
            
            # === PRÉVENTION MALADIES ===
            if mesure.soil_humidity > 75 and mesure.soil_temp > 15:
                for maladie in seuil.get('maladies', []):
                    alertes.append(Alerte(
                        type='prevention',
                        urgence='moyenne',
                        message=f"Conditions favorables au {maladie}",
                        action=f"Surveiller les plants de {culture}, aérer si possible",
                        culture=culture,
                        icon='eye'
                    ))
            
            # === RECOMMANDATIONS GÉNÉRALES ===
            if seuil['humidite_sol']['min'] <= mesure.soil_humidity <= seuil['humidite_sol']['max']:
                recommandations.append(Recommandation(
                    titre=f"Conditions optimales pour {culture}",
                    description=f"Humidité parfaite ({mesure.soil_humidity}%), maintenir ces conditions",
                    priorite="basse",
                    culture=culture,
                    type_action="surveillance"
                ))
        
        # === RECOMMANDATIONS SAISONNIÈRES ===
        saison = self._detecter_saison()
        conseils_saison = self.base_connaissance.get_conseils_saisonniers().get(saison, [])
        for conseil in conseils_saison[:2]:  # Limiter à 2 conseils
            recommandations.append(Recommandation(
                titre=f"Conseil {saison}",
                description=conseil,
                priorite="basse",
                culture="general",
                type_action="conseil"
            ))
        
        return {
            'alertes': alertes,
            'recommandations': recommandations,
            'score_sante': self._calculer_score_sante(mesure, cultures_actives),
            'actions_urgentes': len([a for a in alertes if a.urgence in ['critique', 'haute']])
        }
    
    def _detecter_saison(self):
        """Détecte la saison actuelle"""
        mois = datetime.now().month
        if mois in [3, 4, 5]:
            return 'printemps'
        elif mois in [6, 7, 8]:
            return 'ete'
        elif mois in [9, 10, 11]:
            return 'automne'
        else:
            return 'hiver'
    
    def _calculer_score_sante(self, mesure: MesureCapteur, cultures: List[str]) -> int:
        """Calcule un score de santé global (0-100)"""
        scores = []
        
        for culture in cultures:
            if culture not in self.seuils:
                culture = 'general'
            seuil = self.seuils[culture]
            
            # Score humidité (40% du total)
            if seuil['humidite_sol']['min'] <= mesure.soil_humidity <= seuil['humidite_sol']['max']:
                score_humidite = 100
            elif mesure.soil_humidity < seuil['humidite_sol']['critique']:
                score_humidite = 20
            else:
                # Proportionnel à la distance des seuils
                if mesure.soil_humidity < seuil['humidite_sol']['min']:
                    score_humidite = max(30, 100 - (seuil['humidite_sol']['min'] - mesure.soil_humidity) * 2)
                else:
                    score_humidite = max(60, 100 - (mesure.soil_humidity - seuil['humidite_sol']['max']) * 1.5)
            
            # Score température (30% du total)
            if seuil['temp_sol']['min'] <= mesure.soil_temp <= seuil['temp_sol']['max']:
                score_temp = 100
            else:
                if mesure.soil_temp < seuil['temp_sol']['critique_bas']:
                    score_temp = 20
                elif mesure.soil_temp > seuil['temp_sol']['critique_haut']:
                    score_temp = 30
                else:
                    score_temp = 70
            
            score_culture = (score_humidite * 0.6) + (score_temp * 0.4)
            scores.append(score_culture)
        
        return int(sum(scores) / len(scores)) if scores else 50

# ===== INSTANCE GLOBALE =====
moteur = MoteurIntelligence()
readings_memory = []  # Stockage temporaire

# ===== ROUTES API =====
@app.route("/", methods=["GET"])
def root():
    return jsonify({
        "ok": True, 
        "service": "Jardin Intelligent API",
        "version": "2.0",
        "features": ["analyse_conditions", "alertes", "recommandations", "score_sante"]
    })

@app.route("/ingest", methods=["POST"])
def ingest():
    """Réception des données capteurs + analyse intelligente"""
    data = request.get_json(silent=True) or {}
    print(f"📡 Données reçues: {data}")
    
    # Validation
    soil = data.get("soil")
    temp_soil = data.get("temp_soil")
    lux = data.get("light_lux", None)  # 🔧 CHANGEMENT: light_lux au lieu de lux
    
    if not isinstance(soil, (int, float)) or not isinstance(temp_soil, (int, float)):
        return jsonify({"ok": False, "error": "missing soil or temp_soil"}), 400
    
    # Créer mesure
    mesure = MesureCapteur(
        soil_humidity=int(round(soil)),
        soil_temp=float(temp_soil),
        light_lux=float(lux) if lux else None,
        timestamp=int(time.time() * 1000)
    )
    
    # Stocker en mémoire
    reading = {
        "id": len(readings_memory) + 1,
        "ts": mesure.timestamp,
        "soil": mesure.soil_humidity,
        "temp_soil": mesure.soil_temp,
        "light_lux": mesure.light_lux  # 🔧 CHANGEMENT: light_lux au lieu de lux
    }
    readings_memory.append(reading)
    
    # Garder seulement les 1000 dernières mesures
    if len(readings_memory) > 1000:
        readings_memory[:] = readings_memory[-1000:]
    
    # === ANALYSE INTELLIGENTE ===
    cultures_actives = data.get("cultures", ["tomate"])  # Par défaut tomate
    analyse = moteur.analyser_conditions(mesure, cultures_actives)
    
    print(f"✅ Mesure analysée: Score santé {analyse['score_sante']}/100")
    print(f"🚨 {len(analyse['alertes'])} alertes générées")
    
    return jsonify({
        "ok": True,
        "mesure_sauvee": reading,
        "analyse": {
            "score_sante": analyse['score_sante'],
            "nb_alertes": len(analyse['alertes']),
            "actions_urgentes": analyse['actions_urgentes']
        }
    })

@app.route("/latest", methods=["GET"])
def latest():
    """Dernière mesure avec analyse"""
    if not readings_memory:
        return jsonify(None)
    
    latest_reading = readings_memory[-1]
    
    # Refaire l'analyse pour la dernière mesure
    mesure = MesureCapteur(
        soil_humidity=latest_reading["soil"],
        soil_temp=latest_reading["temp_soil"],
        light_lux=latest_reading["light_lux"]  # 🔧 CHANGEMENT: light_lux
    )
    
    cultures = request.args.get("cultures", "tomate").split(",")
    analyse = moteur.analyser_conditions(mesure, cultures)
    
    return jsonify({
        **latest_reading,
        "analyse": {
            "score_sante": analyse['score_sante'],
            "nb_alertes": len(analyse['alertes']),
            "actions_urgentes": analyse['actions_urgentes']
        }
    })

@app.route("/alertes", methods=["GET"])
def get_alertes():
    """Alertes pour les conditions actuelles"""
    if not readings_memory:
        return jsonify([])
    
    latest_reading = readings_memory[-1]
    mesure = MesureCapteur(
        soil_humidity=latest_reading["soil"],
        soil_temp=latest_reading["temp_soil"],
        light_lux=latest_reading["light_lux"]  # 🔧 CHANGEMENT: light_lux
    )
    
    cultures = request.args.get("cultures", "tomate").split(",")
    analyse = moteur.analyser_conditions(mesure, cultures)
    
    # Convertir les alertes en JSON
    alertes_json = []
    for alerte in analyse['alertes']:
        alertes_json.append({
            "type": alerte.type,
            "urgence": alerte.urgence,
            "message": alerte.message,
            "action": alerte.action,
            "culture": alerte.culture,
            "icon": alerte.icon
        })
    
    return jsonify(alertes_json)

@app.route("/recommandations", methods=["GET"])
def get_recommandations():
    """Recommandations personnalisées"""
    if not readings_memory:
        return jsonify([])
    
    latest_reading = readings_memory[-1]
    mesure = MesureCapteur(
        soil_humidity=latest_reading["soil"],
        soil_temp=latest_reading["temp_soil"],
        light_lux=latest_reading["light_lux"]  # 🔧 CHANGEMENT: light_lux
    )
    
    cultures = request.args.get("cultures", "tomate").split(",")
    analyse = moteur.analyser_conditions(mesure, cultures)
    
    # Convertir les recommandations en JSON
    reco_json = []
    for reco in analyse['recommandations']:
        reco_json.append({
            "titre": reco.titre,
            "description": reco.description,
            "priorite": reco.priorite,
            "culture": reco.culture,
            "type_action": reco.type_action
        })
    
    return jsonify(reco_json)

@app.route("/dashboard", methods=["GET"])
def dashboard():
    """Dashboard complet avec toutes les infos"""
    if not readings_memory:
        return jsonify({"error": "Aucune donnée disponible"})
    
    latest_reading = readings_memory[-1]
    mesure = MesureCapteur(
        soil_humidity=latest_reading["soil"],
        soil_temp=latest_reading["temp_soil"],
        light_lux=latest_reading["light_lux"]  # 🔧 CHANGEMENT: light_lux
    )
    
    cultures = request.args.get("cultures", "tomate").split(",")
    analyse = moteur.analyser_conditions(mesure, cultures)
    
    return jsonify({
        "mesure_actuelle": latest_reading,
        "score_sante": analyse['score_sante'],
        "alertes": [
            {
                "type": a.type,
                "urgence": a.urgence,
                "message": a.message,
                "action": a.action,
                "culture": a.culture,
                "icon": a.icon
            } for a in analyse['alertes']
        ],
        "recommandations": [
            {
                "titre": r.titre,
                "description": r.description,
                "priorite": r.priorite,
                "culture": r.culture,
                "type_action": r.type_action
            } for r in analyse['recommandations']
        ],
        "saison_actuelle": moteur._detecter_saison(),
        "nb_mesures": len(readings_memory)
    })

@app.route("/readings", methods=["GET"])
def get_readings():
    """Historique des mesures"""
    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        limit = 100
    limit = max(1, min(1000, limit))
    
    return jsonify(list(reversed(readings_memory[-limit:])))

if __name__ == "__main__":
    print("🌱 Démarrage du Jardin Intelligent...")
    init_db()
    print("🧠 Moteur d'intelligence activé")
    print("🚀 API disponible sur http://0.0.0.0:5000")
    print("📋 Endpoints: /dashboard, /alertes, /recommandations")
    app.run(host="0.0.0.0", port=5000, debug=True)
