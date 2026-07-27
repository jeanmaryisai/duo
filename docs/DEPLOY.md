# Déployer duo sur Dokploy

Dokploy déploie depuis un dépôt Git. L'app tourne en **Docker Compose** : trois
conteneurs (web, Postgres, Redis), et Traefik devant pour le domaine et le
certificat.

Tout ce qui suit suppose un Dokploy déjà installé sur un VPS.

---

## 0. Ce qui est déjà prêt dans le dépôt

| Fichier | Rôle |
|---|---|
| `Dockerfile` | image de l'app — Daphne, `collectstatic` au build, utilisateur non-root |
| `docker-compose.dokploy.yml` | **la pile de production**. C'est ce fichier-là qu'on donne à Dokploy |
| `docker-compose.yml` | la pile *locale*. Elle publie 5432 et 6379 sur l'hôte exprès. **Ne pas l'utiliser sur un serveur** |
| `.env.dokploy.example` | la liste exacte des variables à coller dans Dokploy |
| `config/settings/prod.py` | refuse de démarrer sans `SECRET_KEY` ni `DATABASE_URL` |

Les deux fichiers compose diffèrent pour une raison : le local ouvre la base et
Redis sur l'hôte pour que tu puisses y brancher `psql`. Sur un VPS, ces deux
mêmes lignes publient une base de données sur l'internet ouvert.

---

## 1. Pousser le dépôt

Il n'y a pas encore de remote. Crée un dépôt **privé** (GitHub, GitLab ou
Gitea — Dokploy parle aux trois), puis :

```bash
git remote add origin git@github.com:TON-COMPTE/duo.git
```

```bash
git push -u origin main
```

`.env` est dans `.gitignore` et dans `.dockerignore` : aucun secret ne part avec
le code, et aucun ne se retrouve dans l'image.

## 2. Créer l'application dans Dokploy

1. **Project → Create Application → Docker Compose.**
2. **Provider** : GitHub (via la GitHub App de Dokploy) ou *Git* avec l'URL SSH
   et une clé de déploiement. Branche : `main`.
3. **Compose Path** : `docker-compose.dokploy.yml` ← à ne pas oublier, sinon il
   prend `docker-compose.yml` et publie ta base de données.

## 3. Les variables d'environnement

Onglet **Environment**, colle le contenu de `.env.dokploy.example` avec de
vraies valeurs :

```
SECRET_KEY=<64 caractères aléatoires>
ALLOWED_HOSTS=duo.tondomaine.com
POSTGRES_USER=duo
POSTGRES_PASSWORD=<un vrai mot de passe>
POSTGRES_DB=duo
```

Pour la clé :

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Deux pièges :

- **Dokploy n'injecte pas ces variables tout seul.** Il les écrit dans un
  `.env` à côté du compose ; c'est le `env_file: [.env]` du compose qui les fait
  entrer. C'est déjà en place.
- **`ALLOWED_HOSTS` sert aussi à `CSRF_TRUSTED_ORIGINS`** (voir `prod.py`). S'il
  est faux, ça ne dit pas « mauvais domaine » : *tous* les formulaires répondent
  403, y compris celui qui crée ton duo.

Ne mets **pas** `DATABASE_URL` ni `REDIS_URL` : le compose les construit vers
les noms de services, et le bloc `environment:` gagne sur `env_file`.

## 4. Le domaine

Onglet **Domains → Add Domain** :

- **Service** : `web`
- **Port** : `8000`
- **Host** : `duo.tondomaine.com`
- **HTTPS** : activé, certificat *Let's Encrypt*

Dokploy écrit lui-même les labels Traefik ; il n'y a rien à mettre dans le
compose. (Le bouton **Preview Compose** montre le fichier final avec les labels,
si tu veux vérifier.)

Fais pointer un enregistrement **A** de `duo.tondomaine.com` vers l'IP du VPS
*avant* de déployer, sinon Let's Encrypt échoue et il faut réessayer.

## 5. Déployer

Bouton **Deploy**. Le premier build prend quelques minutes (il installe les
dépendances et fait `collectstatic`). Au démarrage, le conteneur `web` lance
`manage.py migrate` avant Daphne — il n'y a pas d'étape de migration à faire à
la main.

Ensuite, active **Auto Deploy** dans l'onglet Deployments : Dokploy pose un
webhook et chaque `git push` sur `main` redéploie.

---

## Ce à quoi il faut faire attention

### Un seul conteneur web. Toujours.

Les quatre jeux en direct — le duel aérien, la course, la table de disques, le
concours de tirs — gardent leur simulation **en mémoire du processus**
(`SimManager`, dans `apps/games/core/realtime.py`). Deux répliques, et vos deux
téléphones peuvent atterrir sur deux copies différentes de la même partie et
regarder deux parties différentes.

Le compose fixe `replicas: 1`. Ne l'augmente pas sans avoir d'abord mis un
routage collant par identifiant de partie devant.

### Les websockets

Rien à configurer : Traefik les relaie tel quel, et le client choisit `wss://`
tout seul quand la page est en HTTPS. Si les jeux en direct restent bloqués sur
« En attente de ton duo » alors que vous êtes deux, c'est le domaine qui pointe
au mauvais endroit, pas le socket.

### La base de données

Le volume `pgdata` survit aux redéploiements. Il ne survit pas à la suppression
de l'application dans Dokploy. Deux choses :

- Active les **Backups** de Dokploy sur le service `db` (S3 ou local).
- Le mot de passe Postgres n'est lu qu'à la **première** initialisation du
  volume. Le changer plus tard dans l'onglet Environment ne change pas le mot de
  passe de la base — ça casse juste la connexion. Choisis-le avant le premier
  déploiement.

### Ce qui n'est pas prévu

- Pas de compte, pas d'admin, pas de mot de passe : n'importe qui avec l'URL
  peut créer un salon. C'est le choix de l'app, pas un oubli — mais ça veut dire
  qu'un domaine public est un domaine ouvert. Si ça te gêne, mets une
  authentification basique dans Dokploy devant le domaine.
- Redis n'est pas persistant, et n'a pas à l'être : il ne porte que la
  diffusion temps réel. Le dossier des parties est dans Postgres.
