USE eventpro_db;

-- ─────────────────────────────────────────
-- TENANTS (entreprises abonnées)
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS tenants (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nom_entreprise VARCHAR(200) NOT NULL,
    slogan VARCHAR(255),
    email VARCHAR(150) NOT NULL UNIQUE,
    telephone VARCHAR(20) NOT NULL,
    adresse TEXT,
    ville VARCHAR(100),
    numero_ifu VARCHAR(50),
    nom_patron VARCHAR(150) NOT NULL,
    date_naissance_patron DATE,
    logo VARCHAR(255),
    theme VARCHAR(20) DEFAULT 'clair',
    pin_verrouillage VARCHAR(255),
    actif TINYINT(1) DEFAULT 1,
    date_inscription DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- ─────────────────────────────────────────
-- ABONNEMENTS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS abonnements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    date_debut DATE NOT NULL,
    date_fin DATE NOT NULL,
    montant INT DEFAULT 100000,
    statut ENUM('actif','expire','suspendu') DEFAULT 'actif',
    date_paiement DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- UTILISATEURS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    nom VARCHAR(100) NOT NULL,
    prenom VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL,
    telephone VARCHAR(20),
    mot_de_passe VARCHAR(255) NOT NULL,
    role ENUM('patron','gestionnaire','magasinier') NOT NULL,
    question_secrete_1 TEXT,
    reponse_secrete_1 VARCHAR(255),
    question_secrete_2 TEXT,
    reponse_secrete_2 VARCHAR(255),
    token_reset VARCHAR(255),
    token_expiration DATETIME,
    actif TINYINT(1) DEFAULT 1,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- SESSIONS VERROUILLAGE
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sessions_verrou (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    verrouille TINYINT(1) DEFAULT 0,
    derniere_activite DATETIME,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- CATEGORIES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS categories (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    nom VARCHAR(100) NOT NULL,
    description TEXT,
    icone VARCHAR(50),
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- ARTICLES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS articles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    categorie_id INT NOT NULL,
    nom VARCHAR(150) NOT NULL,
    description TEXT,
    prix_location INT NOT NULL DEFAULT 0,
    prix_caution INT DEFAULT 0,
    actif TINYINT(1) DEFAULT 1,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (categorie_id) REFERENCES categories(id)
);

-- ─────────────────────────────────────────
-- VARIANTES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS variantes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    article_id INT NOT NULL,
    couleur VARCHAR(50),
    taille VARCHAR(50),
    matiere VARCHAR(100),
    etat ENUM('Neuf','Bon état','Usé') DEFAULT 'Bon état',
    reference VARCHAR(100),
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- STOCK
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stock (
    id INT AUTO_INCREMENT PRIMARY KEY,
    variante_id INT NOT NULL,
    quantite_totale INT DEFAULT 0,
    quantite_disponible INT DEFAULT 0,
    quantite_louee INT DEFAULT 0,
    seuil_alerte INT DEFAULT 10,
    FOREIGN KEY (variante_id) REFERENCES variantes(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- MOUVEMENTS STOCK
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS mouvements_stock (
    id INT AUTO_INCREMENT PRIMARY KEY,
    variante_id INT NOT NULL,
    type_mouvement ENUM('entree','sortie','retour','casse','ajustement') NOT NULL,
    quantite INT NOT NULL,
    motif TEXT,
    user_id INT,
    date_mouvement DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (variante_id) REFERENCES variantes(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- ─────────────────────────────────────────
-- CLIENTS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS clients (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    nom VARCHAR(100) NOT NULL,
    prenom VARCHAR(100) NOT NULL,
    telephone VARCHAR(20) NOT NULL,
    telephone2 VARCHAR(20),
    email VARCHAR(150),
    quartier VARCHAR(100),
    ville VARCHAR(100),
    notes TEXT,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- PARTENAIRES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS partenaires (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    nom_entreprise VARCHAR(200) NOT NULL,
    nom_contact VARCHAR(150),
    telephone VARCHAR(20) NOT NULL,
    email VARCHAR(150),
    adresse TEXT,
    notes TEXT,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- EVENEMENTS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS evenements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    client_id INT NOT NULL,
    type_evenement VARCHAR(100) NOT NULL,
    date_evenement DATE NOT NULL,
    heure_debut TIME,
    heure_fin TIME,
    lieu VARCHAR(255),
    ville VARCHAR(100),
    nombre_invites INT,
    notes TEXT,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (client_id) REFERENCES clients(id)
);

-- ─────────────────────────────────────────
-- COMMANDES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS commandes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    client_id INT NOT NULL,
    evenement_id INT,
    numero_commande VARCHAR(50) NOT NULL UNIQUE,
    statut ENUM('devis','confirme','en_preparation','livre','retourne','solde','annule') DEFAULT 'devis',
    date_debut_location DATE NOT NULL,
    date_fin_location DATE NOT NULL,
    nombre_jours INT DEFAULT 1,
    montant_total INT DEFAULT 0,
    montant_caution INT DEFAULT 0,
    montant_paye INT DEFAULT 0,
    montant_restant INT DEFAULT 0,
    caution_rendue TINYINT(1) DEFAULT 0,
    notes TEXT,
    user_id INT,
    date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (client_id) REFERENCES clients(id),
    FOREIGN KEY (evenement_id) REFERENCES evenements(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- ─────────────────────────────────────────
-- LIGNES DE COMMANDE
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS commande_lignes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL,
    variante_id INT,
    partenaire_id INT,
    designation VARCHAR(255) NOT NULL,
    quantite INT NOT NULL,
    prix_unitaire INT NOT NULL,
    nombre_jours INT DEFAULT 1,
    sous_total INT NOT NULL,
    est_partenaire TINYINT(1) DEFAULT 0,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE,
    FOREIGN KEY (variante_id) REFERENCES variantes(id),
    FOREIGN KEY (partenaire_id) REFERENCES partenaires(id)
);

-- ─────────────────────────────────────────
-- PAIEMENTS CLIENTS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS paiements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL,
    montant INT NOT NULL,
    type_paiement ENUM('especes','mobile_money','virement','cheque') DEFAULT 'especes',
    reference VARCHAR(100),
    notes TEXT,
    user_id INT,
    date_paiement DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- ─────────────────────────────────────────
-- CAUTIONS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cautions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL UNIQUE,
    montant_verse INT NOT NULL,
    montant_deduction INT DEFAULT 0,
    motif_deduction TEXT,
    montant_rembourse INT DEFAULT 0,
    statut ENUM('en_cours','partiellement_rendue','rendue','perdue') DEFAULT 'en_cours',
    date_versement DATETIME DEFAULT CURRENT_TIMESTAMP,
    date_remboursement DATETIME,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- FACTURES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS factures (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL,
    numero_facture VARCHAR(50) NOT NULL UNIQUE,
    type_facture ENUM('devis','facture','recu') DEFAULT 'facture',
    montant_total INT NOT NULL,
    fichier_pdf VARCHAR(255),
    date_generation DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- EMPRUNTS PARTENAIRES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS partenaire_emprunts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    partenaire_id INT NOT NULL,
    commande_id INT,
    designation VARCHAR(255) NOT NULL,
    quantite INT NOT NULL,
    prix_unitaire INT NOT NULL,
    montant_total INT NOT NULL,
    quantite_retournee INT DEFAULT 0,
    statut ENUM('en_cours','partiellement_retourne','retourne') DEFAULT 'en_cours',
    date_emprunt DATETIME DEFAULT CURRENT_TIMESTAMP,
    date_retour DATETIME,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
    FOREIGN KEY (partenaire_id) REFERENCES partenaires(id),
    FOREIGN KEY (commande_id) REFERENCES commandes(id)
);

-- ─────────────────────────────────────────
-- PAIEMENTS PARTENAIRES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS partenaire_paiements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    emprunt_id INT NOT NULL,
    montant INT NOT NULL,
    notes TEXT,
    date_paiement DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (emprunt_id) REFERENCES partenaire_emprunts(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- EQUIPES
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS equipes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL,
    nom VARCHAR(100) NOT NULL,
    chef_equipe VARCHAR(100),
    telephone VARCHAR(20),
    actif TINYINT(1) DEFAULT 1,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- LIVRAISONS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS livraisons (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL,
    equipe_id INT,
    adresse_livraison TEXT,
    date_livraison DATETIME,
    date_retour_prevu DATETIME,
    statut ENUM('planifie','en_route','livre','retour_en_cours','termine') DEFAULT 'planifie',
    notes TEXT,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE,
    FOREIGN KEY (equipe_id) REFERENCES equipes(id)
);

-- ─────────────────────────────────────────
-- RETOURS
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS retours (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commande_id INT NOT NULL,
    user_id INT,
    quantite_attendue INT,
    quantite_recue INT,
    quantite_cassee INT DEFAULT 0,
    quantite_manquante INT DEFAULT 0,
    montant_penalite INT DEFAULT 0,
    notes TEXT,
    date_retour DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (commande_id) REFERENCES commandes(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- ─────────────────────────────────────────
-- PARAMETRES ENTREPRISE
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS parametres (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id INT NOT NULL UNIQUE,
    theme VARCHAR(20) DEFAULT 'clair',
    mot_de_passe_verrou VARCHAR(255),
    minutes_inactivite INT DEFAULT 5,
    devise VARCHAR(10) DEFAULT 'FCFA',
    format_numero_facture VARCHAR(50) DEFAULT 'FACT-{YYYY}-{NNN}',
    pied_de_page_facture TEXT,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- ─────────────────────────────────────────
-- LOGS SUPER ADMIN
-- ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS super_admin_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    action VARCHAR(255) NOT NULL,
    details TEXT,
    tenant_id INT,
    date_action DATETIME DEFAULT CURRENT_TIMESTAMP
);
