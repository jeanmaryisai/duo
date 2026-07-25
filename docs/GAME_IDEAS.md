# Idées de jeux

Contraintes que chaque idée respecte : chacun sur **son téléphone**, **en appel
vocal**, aucun contenu à fournir (pas de banque de mots ni de quiz), dessinable
en **pixel art**, et ça tient dans le contrat moteur existant (voir
`CLAUDE.md`).

L'atout de duo, c'est que **les deux écrans peuvent montrer des choses
différentes**. Presque toutes les bonnes idées ci-dessous s'appuient là-dessus.

---

## Ce qui est déjà construit

| Jeu | Genre | Coop ? |
|---|---|---|
| Nombre juste | déduction | non |
| Code secret (chiffres **et** mots) | déduction | non |
| Duel aérien | action temps réel | non |
| **Miroir** | expression / langage | non |
| **Désamorçage** | asymétrique, chrono | **oui** |
| **Lancer franc** | précision | non |
| **Disques** | adresse, tour par tour | non |
| **Course** | pilotage temps réel | non |

Les idées ci-dessous ne recyclent aucun de ces huit.

---

# Partie 1 — D'autres jeux où l'on gagne ensemble

Désamorçage a ouvert la porte : un seul résultat pour deux. Voici cinq
coopératifs qui ne se ressemblent pas entre eux.

## 1. Le phare ★ recommandé

**Le pitch.** Tu pilotes un bateau dans le brouillard. Ton duo a la carte, mais
pas le bateau.

**Une manche.** Écran A : la proue, deux secondes de visibilité, une barre et
une manette de gaz. Écran B : la carte complète des récifs et du chenal — mais
la position de A n'y est indiquée qu'**une fois toutes les huit secondes**, par
un point qui s'efface. B doit donc anticiper et parler d'avance : « dans trois
secondes, tribord toute ». Vous livrez la cargaison avant la marée, ou vous
vous échouez ensemble.

**Pourquoi ça marche à deux.** L'information est périmée des deux côtés : A
voit le présent sans le contexte, B voit le contexte sans le présent. Ni
l'un ni l'autre ne peut décider seul.

**Technique.** Temps réel, sur le harnais partagé (`apps/games/core/realtime.py`)
— c'est exactement le même moule que la Course. La rédaction : A ne reçoit pas
la carte, B ne reçoit la position qu'à intervalle fixe.

**Coût.** M. La géométrie du chenal se génère comme le circuit de la Course.

## 2. La corde

**Le pitch.** Vous êtes encordés. Si l'un tombe, l'autre le retient — ou tombe
avec lui.

**Une manche.** Deux grimpeurs sur une paroi pixel, un par écran, reliés par
une corde qui a une longueur maximale. Chacun grimpe à son rythme, mais si
l'écart dépasse la corde, celui qui traîne est arraché. Les prises se cassent
après quelques secondes. Il faut donc en permanence négocier : « attends, je
suis sur une mauvaise prise » / « je ne peux pas, la mienne part ».

**Pourquoi ça marche à deux.** La contrainte est physique et permanente. Vous
ne pouvez littéralement pas jouer chacun de votre côté.

**Technique.** Temps réel léger : deux positions, une contrainte de distance,
des prises avec une durée de vie. Le harnais existant suffit.

**Coût.** M.

## 3. Le service

**Le pitch.** Un comptoir, des commandes qui tombent, et vous êtes deux à
courir.

**Une manche.** Les tickets arrivent sur l'écran de A. Les stations (la
friteuse, le grill, la boisson) sont sur l'écran de B — et chacune a un temps
de cuisson : trop tôt c'est cru, trop tard c'est brûlé. A ne voit pas les
minuteurs, B ne voit pas les commandes. Vous servez le plus de clients possible
en cinq minutes.

**Pourquoi ça marche à deux.** C'est le seul jeu de la liste où vous allez vous
couper la parole — et c'est le but.

**Technique.** Tour par tour suffirait, mais le chrono le rend meilleur en
temps réel. Rien de neuf côté moteur.

**Coût.** M/L — le générateur de commandes doit rester équilibré ; c'est le
même risque que le générateur de bombes, à borner par des tests.

## 4. Le pont

**Le pitch.** Vous construisez un pont chacun de votre côté. Il faudra bien
qu'il se rejoigne au milieu.

**Une manche.** Chacun voit sa moitié de ravin et pose des poutres à tour de
rôle, avec un budget commun. Vous ne voyez **que la dernière colonne** de la
moitié de l'autre. À la fin, le train traverse : soit il passe, soit il tombe,
pour vous deux. Le score, c'est le budget restant.

**Pourquoi ça marche à deux.** Il faut se décrire des hauteurs et des angles,
et se faire confiance sur un chiffre qu'on ne peut pas vérifier.

**Technique.** Tour par tour pur, un `BaseEngine` avec des `@action`, moitié de
plateau masquée dans `public_state`. Très proche de Miroir.

**Coût.** S/M. Le moins risqué des cinq.

## 5. Les deux clés

**Le pitch.** Un coffre, deux serrures. Il faut tourner **exactement en même
temps**.

**Une manche.** Chacun a un cadran et une aiguille qui tourne. A voit la
position de son aiguille mais pas la fenêtre à viser ; B voit la fenêtre de A
mais pas son aiguille — et réciproquement. Vous devez donc vous compter le
départ à voix haute, à l'aveugle. Trois serrures de plus en plus serrées.

**Pourquoi ça marche à deux.** C'est du timing verbal pur. « Trois, deux,
un… » et c'est tout le jeu.

**Coût.** S — le plus rapide à livrer de toute la page.

---

# Partie 2 — À quatre, pour deux couples

## D'abord, la vérité technique

**L'app ne sait pas compter jusqu'à quatre aujourd'hui.** Un `Couple` a
exactement deux `Membership`, `BaseEngine.opponent_id()` renvoie *l'autre*
(au singulier), `swap_turn()` alterne entre deux, et le harnais temps réel
démarre à `len(subscribers) >= 2`.

Ce qu'il faudrait, dans l'ordre :

1. **Une table.** Soit un modèle `Table` qui regroupe deux `Couple`, soit —
   plus propre — généraliser `Couple` en `Room` avec N membres et garder
   « duo » comme le cas N=2. Le second chemin touche plus de fichiers mais
   supprime la notion de cas particulier au lieu de l'empiler.
2. **Un ordre de tour** à la place de `swap_turn`/`opponent_id` : une liste
   d'identifiants et un index. Une quinzaine de lignes dans `engine.py`, plus
   la mise à jour des huit moteurs existants.
3. **Des équipes** : `state["teams"]` et un `results()` qui sait rendre deux
   lignes « win » et deux lignes « loss ». `_settle` sait déjà ne pas inventer
   de vainqueur quand plusieurs lignes gagnent (c'est ce qui a été fait pour
   Désamorçage), donc ce morceau-là est déjà en place.
4. **Le harnais temps réel** : remplacer le `>= 2` codé en dur par le nombre de
   joueurs attendus.

Compter **une bonne journée** pour les quatre points, avant le premier jeu à
quatre. Les trois premières idées ci-dessous ne coûtent presque rien **une fois
ça fait** — c'est le socle qui coûte, pas les jeux.

## 1. Duel aérien 2 contre 2 ★ le meilleur rapport qualité/effort

Le ciel existe déjà, les avions sont déjà une `dict[pid, Plane]`, les
malédictions et les boîtes mystère sont déjà là. Il manque : une couleur par
équipe, du tir ami désactivé, et des vies **communes** par équipe (six pour
deux). Le chantier (`le-chantier`) est déjà la carte faite pour ça — des murs
partout, donc de la couverture et des angles morts.

**Ce que ça change à quatre.** Vous jouez chacun avec votre blonde/chum contre
l'autre couple, sur deux appels vocaux séparés. Le duel devient de la
coordination : « je le tiens à gauche, passe derrière lui ».

**Coût, une fois le socle fait.** S.

## 2. Course à quatre

Même histoire : `Track.cars` est déjà un dictionnaire. Quatre voitures sur la
grille, un classement au lieu d'un vainqueur, et le score en points de Grand
Prix. En équipes : c'est **l'addition des deux places** qui compte, donc bloquer
volontairement pour laisser passer son duo devient un vrai coup.

**Coût, une fois le socle fait.** S.

## 3. Miroir en chaîne — le téléphone arabe

A dessine et décrit à B. B redessine **sans voir** et décrit à C. C à D. À la
fin, on affiche les quatre dessins côte à côte. Le score, c'est la ressemblance
entre le premier et le dernier — mais l'intérêt, c'est de voir *où* ça a
dérapé.

Le moteur de Miroir fait déjà tout ça ; il faut juste une chaîne de couloirs au
lieu de deux, et un ordre de passage.

**Coût, une fois le socle fait.** S/M. **C'est celui qui fera le plus rire.**

## 4. Désamorçage croisé ★ le plus intéressant des quatre

Deux bombes, deux manuels — mais **les manuels sont échangés entre les
couples**. Ton chum/ta blonde tient une bombe ; le manuel de cette bombe-là est
dans les mains de l'autre couple. Vous êtes donc obligés de vous parler
*à travers* les couples, et un couple ne peut pas gagner sans l'autre… sauf
qu'un seul chrono tourne pour les deux bombes, et qu'on peut choisir d'aider
son propre monde en premier.

**Pourquoi c'est le plus intéressant.** C'est le seul de la liste qui n'est ni
2v2 ni coopératif à quatre : c'est **une coopération obligatoire entre
adversaires**. Personne n'a écrit ce jeu-là.

**Coût, une fois le socle fait.** M — le générateur existe, c'est le routage
des rôles à quatre qui est neuf.

## 5. Disques à quatre

Quatre jeux de disques, toujours deux camps. Vous jouez à tour de rôle autour
de la table et vous pouvez toujours tirer **n'importe quel** disque — y compris
celui de votre propre partenaire, ce qui devient une manière de s'engueuler
gentiment. Le plateau et la physique ne bougent pas d'une ligne.

**Coût, une fois le socle fait.** S.

## 6. Les enchères muettes

Chacun a une main que personne d'autre ne voit. On mise à tour de rôle sur des
lots. Avant la partie, chaque couple s'accorde **un seul signal** (un émote du
chat, une couleur de mascotte) et a le droit de s'en servir trois fois. Tout le
sel est là : votre code est visible par l'autre couple, mais pas compréhensible
— jusqu'à ce qu'ils le devinent.

**Coût, une fois le socle fait.** M. C'est le seul qui demande de vrais
équilibrages de valeurs.

---

## Recommandation

**À deux, pour tout de suite :** *Les deux clés* (coût S, se livre en une
soirée) puis *Le phare* (le plus beau des cinq, et il réutilise le harnais
temps réel qui vient d'être extrait).

**À quatre :** ne pas commencer par un jeu. Commencer par le socle (la table,
l'ordre de tour, les équipes) — ensuite *Duel aérien 2v2* tombe presque tout
seul, et *Désamorçage croisé* est celui qui vaut le détour.
