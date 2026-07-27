# duo

Une app web à deux, pour un couple. Un fil de discussion avec des mascottes en
pixel art, et neuf jeux qui supposent que **vous êtes au téléphone ensemble**
pendant que vous jouez.

La règle autour de laquelle tout le code est construit : **l'app tient le
carnet, ce sont les joueurs qui réfléchissent.** Elle garde le nombre que tu as
caché pour pouvoir le révéler à la fin, elle note le « plus haut » que ton duo a
dit à voix haute, et elle refuse de te dire quoi que ce soit que vous ne vous
êtes pas dit vous-mêmes.

---

## Comment on entre

**Il n'y a aucun compte.** Pas de mot de passe, pas de Google, pas d'admin. Tu
ouvres le site, tu es un joueur (une ligne en session), tu crées un salon, et tu
lis le code à ton duo qui l'entre dans « Rejoindre ». C'est tout.

Tant que vous n'êtes pas deux, le salon fonctionne — le fil marche, le code
d'invitation est affiché, et les boutons « Lancer » restent désactivés parce
que le serveur refuse de créer une partie pour un duo d'une personne.

**Une partie à la fois.** Pour en lancer une autre, il faut finir celle en cours
ou la quitter — et quitter, c'est abandonner : la partie se termine, disparaît,
et ton duo est prévenu tout de suite.

Quand une partie se termine, un bouton **Rejouer** apparaît là où était
« Quitter » : même jeu, même mode, mêmes réglages. Vous pouvez appuyer tous les
deux en même temps sans problème — le second appui rejoint la partie que le
premier vient de créer.

## Quand tu attends

Dès que tu envoies quelque chose que ton duo doit répondre — un code verrouillé,
une proposition, un tir armé, une demande d'assistance — une **barre apparaît en
haut de la page** et te dit quoi, et depuis combien de temps. Toujours au même
endroit, dans tous les jeux : la réponse à « est-ce que c'est parti ? » ne doit
pas dépendre du jeu auquel tu es en train de jouer.

Et si ton duo n'a pas la page ouverte, la barre passe à l'abricot et te le dit —
parce qu'attendre quelqu'un qui a fermé l'onglet, ce n'est pas attendre.

## Ton personnage

Une mascotte, dessinée pixel par pixel dans un canvas : **6 animaux** (chat,
renard, lapin, grenouille, panda, hibou) × **6 accessoires** (rien, nœud, fleur,
casquette, lunettes, couronne) × **2 couleurs**. Rien là-dedans n'est genré :
c'est de l'assemblage libre. Ça se change sur `/me/`, avec un aperçu en direct.

Les deux couleurs — **framboise** et **vert feuille** — veulent dire *qui*,
partout dans l'app : ta ligne, ton couloir, ton avion, ton disque. Elles ne
veulent jamais dire *bien* ou *mal* ; pour ça il y a le doré et l'abricot.

## Le fil

Une **bulle flottante** dans un coin, avec un compteur de non-lus. Ouverte,
c'est un panneau par-dessus la page — sur un téléphone, le jeu garde l'écran.

Dedans il y a deux choses différentes :

- les **émotes**, qui sont des messages et restent dans le fil ;
- les **blasts**, qui ne sont pas des messages : cœurs, confettis, orage,
  étoiles, bisou, secousse. Ils prennent **les deux écrans en entier**, dessinés
  en pixels. Limités à un par 1,2 s côté serveur, pour qu'un appui long ne
  fasse pas clignoter le téléphone de l'autre.

Et sur les pages de salon, **la ligne** : un câble tendu entre vos deux
mascottes, qui bouge quand il se passe quelque chose. C'est le seul mouvement
permanent de l'app ; tout le reste bouge parce que quelqu'un a fait quelque
chose.

---

## Les neuf jeux

### Nombre juste — déduction
Chacun cache un nombre, chacun essaie de trouver celui de l'autre. Tu proposes
à voix haute, ton duo répond « plus haut » ou « plus bas », **et c'est toi qui
l'inscris**. À la révélation, l'app rejoue tous les indices notés contre le vrai
nombre et dit lesquels ne collaient pas. Modes : guidé, aveugle (oui/non),
mémoire (rien à l'écran), sprint (sept essais).

### Code secret — déduction, chiffres **ou** mots
Le même principe, en positionnel. Tu proposes un code ; **c'est ton duo qui
corrige**, puisqu'il est le seul à voir son propre code. Il tape sur chaque
case : **verte** = bien placée, **jaune** = le bon symbole mais ailleurs, vide =
absente. Un tour, c'est donc deux coups : tu proposes, il corrige.

Chiffres ou mots, c'est le même moteur — et **tu choisis la longueur** que tu
veux au lancement, de 3 à 8.

Quand ton duo trouve, il y a un bouton **« Tout bon — c'est percé »** : une
pression allume les quatre cases en vert, une deuxième envoie. Deux appuis au
lieu de huit — et deux plutôt qu'un parce que ça termine la manche, et qu'un
bouton d'un seul appui qui termine une partie est un bouton avec lequel on
termine une partie par accident.

### Duel aérien — temps réel
Deux avions dans un ciel qui boucle, **trois vies chacun**. Cinq cartes, avec
des rochers ronds et des **murs rectangulaires derrière lesquels on s'abrite** —
les balles s'y arrêtent. Deux sortes d'objets tombent : une **caisse** montre ce
qu'elle contient et est toujours bonne à prendre ; une **boîte mystère** est un
pari, et c'est le seul endroit où se cachent les six malédictions.

Deux ressources à gérer : **sept balles** puis il faut recharger, et une
**réserve de poussée d'une seconde et demie** qui se vide si tu tiens les gaz.
Elle se remplit dès que tu lâches, mais deux fois moins vite qu'elle ne se
vide — brûler est rapide, récupérer prend près de trois secondes. Vide, tu
voles encore, mais mollement.

Commandes : **deux joysticks** sur téléphone (pouce gauche pour voler, pouce
droit pour viser et tirer), clavier + souris sur portable. Bouton plein écran,
et un rappel de tourner le téléphone — ça se joue à l'horizontale.

### Miroir — mémoire
Tu dessines sur une grille pixel avec une **réserve de peinture limitée**, puis
tu verrouilles. Ton duo a droit à un **coup d'œil de quelques secondes** sur ton
dessin — après ça il disparaît, et il doit le refaire de mémoire. À la fin, les
deux dessins se superposent et ses erreurs sont cerclées.

**Les points**, par case du dessin original : **2** si elle est au bon endroit
*et* de la bonne couleur, **1** si tu as trouvé le bon pixel mais pas la bonne
peinture, **−1** pour une case peinte là où il n'y avait rien. Les cases vides
laissées vides ne valent rien — sinon un tableau blanc aurait déjà la moitié des
points. Et le −1 n'est pas de la décoration : sans lui, peindre tout ce que ton
budget permet serait le meilleur coup du jeu, puisqu'une case couverte de la
mauvaise couleur rapporte quand même un point.

Tout est réglable au lancement : résolution, couleurs, peinture, durée et
nombre de coups d'œil.

### Désamorçage — coopératif
Une bombe, quatre minutes, et **vous gagnez ou perdez ensemble**. À chaque
module, l'un tient la bombe et l'autre a le manuel — et **vous changez de rôle
au module suivant**, donc personne ne passe la partie à lire. Trois modules :
les fils, le clavier, l'afficheur. Trois erreurs et ça explose. Tout est généré
et toujours solvable (c'est vérifié sur des milliers de bombes).

### Lancer franc — précision
Le panier est **à droite**, au bout du terrain. Glisse depuis le ballon : la
direction donne l'angle, la longueur donne la force. Le **serveur** fait voler
le ballon et vous renvoie à tous les deux exactement la même trajectoire — et le
verdict n'arrive qu'**une fois le ballon retombé**, pas au lancer.

Le vent n'est pas un chiffre invisible, c'est un **endroit** : des couloirs
d'air traversent le terrain, avec des chevrons qui montrent le sens et la force.
Le ballon n'est poussé que pendant qu'il en traverse un. Passe au-dessus, en
dessous, ou sers-t'en.

**Une manche, c'est deux tirs : le tien et le sien, dans exactement le même
air.** Les couloirs ne bougent qu'une fois que vous avez tiré tous les deux, et
l'en-tête compte les manches plutôt que les tirs. Avant, l'air était tiré au sort
à chaque tir — ce qui pouvait donner une manche calme à l'un et une bourrasque à
l'autre. Ce n'était pas une difficulté, c'était un tirage au sort par-dessus le
jeu.

### Concours de tirs — précision, personne n'attend
L'autre jeu de basket, et l'inverse de Lancer franc en tout point. **Vous êtes
tous les deux face au panier** — un vrai point de vue en profondeur, pas de
profil — et vous tirez autant que vous voulez pendant deux minutes. Le plus de
paniers gagne. Il y a juste une **petite recharge** après chaque tir, la barre
sous tes pieds, pour qu'appuyer vite ne soit pas une tactique.

**Les ballons se cognent.** Deux tirs en l'air sont deux vrais ballons : sortir
le sien de sa trajectoire est un coup comme un autre. C'est la seule façon de
vous gêner l'un l'autre, alors elle compte.

**Un seul geste** : glisse vers le haut, la longueur donne la force,
l'inclinaison donne le côté. Plus tu tires fort, plus la trajectoire est tendue —
c'est un choix, pas deux.

Et **le panier glisse** de gauche à droite dans presque tous les modes. Sans ça
il n'y aurait qu'une seule bonne force, et les deux minutes seraient un test de
frappe. Le mode *Panier fixe* existe pour ceux qui veulent exactement ça.

### Disques — adresse, en temps réel
Ton camp est en bas, celui de ton duo en haut, séparés par un mur avec **une
seule ouverture au centre**. Une fronde pour viser. Le premier à envoyer
**tous** ses disques en face gagne.

**La table ne s'arrête jamais.** Personne n'attend personne : tu tires quand tu
veux, et un disque que ton duo a lâché il y a deux secondes roule encore pendant
que tu vises. Deux règles en découlent : un disque doit être **arrêté** pour être
tiré — sinon tu le piloterais en vol — et tu gagnes quand tous tes disques sont
**immobiles** de l'autre côté, parce qu'un disque qui traverse le camp d'en face
en direction d'une bande n'est arrivé nulle part.

Une demi-seconde de recharge entre tes tirs, pour que la table ait un rythme.

**Tu ne touches que ton côté du mur.** Tes disques pas encore passés, et les
siens qui ont atterri chez toi — ceux-là comptent pour lui, alors les renvoyer de
l'autre côté reste le meilleur coup de défense. Ce qui est au-delà du mur est
hors de portée, et s'affiche en retrait. Ton camp est encadré d'un liseré de ta
couleur.

Cinq sortes de mobilier sur la table : les **quilles** d'acier renvoient, les
**ressorts** de laiton renvoient *plus fort* que tu n'as tiré, les **biais**
dévient de travers (la seule chose qui envoie un disque là où il ne visait pas),
les **poutres** bloquent, et le **sable** mange la vitesse. Le mode *L'atelier* a
tout, la *table nue* n'a rien.

### Course — temps réel
Deux voitures, **sept circuits**, des plaques de turbo. Hors piste ça freine tout
seul, et vous pouvez vous pousser dans les virages. Les points de passage sont
ordonnés : on ne peut pas couper. Sur téléphone : **volant à gauche, gaz et
frein à droite**.

La difficulté, c'est d'abord **la largeur de la route** : l'anneau est une
autoroute, les épingles sont un chemin. Et il y en a un qui **se croise en son
milieu** — Le huit — où deux fois par tour vous arrivez au même endroit par deux
côtés différents, sans rien pouvoir faire quant au moment.

Les **flaques d'huile** ne te ralentissent pas : elles te prennent ton adhérence.
Tu gardes exactement la vitesse que tu avais et tu perds le droit de changer
d'avis. Freine avant, pas dedans — et il y a toujours un passage propre d'un
côté, jamais en travers de toute la route.

Du sprint de trois tours à la montagne de quatorze.

---

## La structure

```
config/              réglages (base/dev/prod/test), asgi, routes websocket
apps/accounts        le joueur : une ligne de session, ni courriel ni mot de passe
apps/couples         Couple + Membership, codes d'invitation, LA vérification d'accès
apps/realtime        le fil, le registre de handlers socket, RoomConsumer, les blasts
apps/games/core      registre, contrat moteur, Match/MatchEvent/MatchScore,
                     services (le seul chemin d'écriture), realtime.py (le
                     harnais partagé des jeux temps réel)
apps/games/…         un jeu = une app Django qui s'enregistre toute seule
static/js            bus, socket, mascot, line, chat, blast, joystick, pixelpad,
                     waiting (LA barre d'attente), et un module par jeu dans
                     games/
templates/partials   la ligne + les mascottes (plein format et en coin)
templates/           base, salon, appairage, une page par jeu, partiels
docs/                le contrat temps réel, le déploiement, les idées de jeux
```

### Ce qui tient l'ensemble

Un **registre** : un jeu est une app Django qui déclare un `GameSpec` dans son
`AppConfig.ready()`. Rien dans `core` ne connaît un jeu en particulier, et
ajouter un dixième jeu ne demande de toucher à `core` pour aucune raison —
Concours de tirs, le neuvième, n'a rien changé dedans.

Un **seul chemin d'écriture** : toute action passe par
`services.apply_action`, qui verrouille la ligne, vérifie l'appartenance,
appelle le moteur, écrit le journal d'événements et diffuse. Rien d'autre
n'écrit dans `Match.state`.

Un **seul endroit qui cache** : `engine.public_state(match, viewer)`. C'est de
là que sortent tous les états envoyés, et c'est donc le seul endroit où un
secret peut fuir. C'est ce qui permet à Désamorçage d'envoyer la bombe à l'un et
le manuel à l'autre sans code spécial ailleurs.

Deux **formes de jeu**, et rien d'autre :

- **Coup déterministe** (Lancer franc) — un tour, c'est une impulsion. Le serveur
  simule tout et renvoie les images ; les deux navigateurs rejouent les mêmes.
  Aucun socket propre, rien à désynchroniser. C'est la bonne forme quand
  l'attente entre les tours *fait partie* du jeu.
- **Simulation vivante** (Duel aérien, Course, Concours de tirs, Disques) — la vérité est
  une boucle sur le serveur, à 40 Hz, avec 20 instantanés par seconde sur le fil.
  Le jeu ne fournit que sa physique ; la boucle, la diffusion, la pause quand
  quelqu'un se déconnecte et l'enregistrement du résultat sont partagés.

Dans les deux cas, **un résultat n'est jamais une action que le navigateur peut
envoyer**. Un navigateur ne peut pas se déclarer vainqueur.

Le détail de chaque message qui traverse un socket est dans
[`docs/REALTIME_CONTRACT.md`](docs/REALTIME_CONTRACT.md). Les invariants à ne
pas casser sont dans [`CLAUDE.md`](CLAUDE.md).

---

## Faire tourner

```bash
docker compose up -d            # db + redis + web
```

Cette pile-là publie Postgres et Redis sur l'hôte, exprès, pour pouvoir y
brancher `psql`. **Elle n'est pas faite pour un serveur.** Pour déployer, il y a
`docker-compose.dokploy.yml` et [`docs/DEPLOY.md`](docs/DEPLOY.md).

Ou en local :

```bash
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
make run                        # daphne sur :8000
make test                       # pytest
```

## Ce qui n'est pas fait

- Les simulations vivantes tiennent leur état en mémoire : plus d'un worker ASGI
  demanderait du routage collant. Pour deux personnes, c'est très bien.
- Pas de limite de débit sur le fil, au-delà du throttle des mascottes et du
  délai de 1,2 s entre deux blasts.
- `chat.typing` et `presence.call` existent côté serveur, sans interface.
- Un `Couple`, c'est exactement deux personnes. Jouer à quatre demande un vrai
  travail sur le modèle — c'est chiffré dans `docs/GAME_IDEAS.md`.
- **Concours de tirs n'a jamais été joué à deux vraies personnes.** Il demande
  deux navigateurs connectés en même temps, et deux onglets sur la même machine
  partagent les cookies : le terrain a été vérifié en injectant un instantané
  réel du serveur dans le rendu. La physique, elle, est couverte par les tests.
- Le duel aérien et la course n'ont **jamais été testés sur deux vrais
  téléphones** : les joysticks sont codés et le CSS ne les affiche que sur écran
  tactile, mais l'essai au pouce reste à faire.
