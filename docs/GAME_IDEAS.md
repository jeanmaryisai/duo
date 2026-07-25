# Idées de jeux — à deux, au téléphone

Contraintes que chaque idée respecte : **exactement deux joueurs**, chacun sur
**son téléphone**, **en appel vocal**, aucun contenu à fournir (pas de banque de
mots ni de quiz), dessinable en **pixel art**, et ça tient dans le contrat
moteur existant (voir `CLAUDE.md`). Rien ici ne recycle Nombre juste, Code
secret ou Duel aérien.

L'atout de duo, c'est que **les deux écrans peuvent montrer des choses
différentes**. Les meilleures idées ci-dessous s'appuient là-dessus.

---

## 1. Désamorçage — coopératif, temps réel ★ recommandé

**Le pitch.** Une bombe entre vous deux : l'un la voit, l'autre a le manuel. Ni
l'un ni l'autre ne peut gagner seul, et il reste quatre minutes.

**Une manche.** Écran A : un boîtier pixel avec des fils de couleur, des
interrupteurs, un afficheur. Écran B : les règles — « coupe le fil bleu sauf
s'il y a plus de deux voyants allumés, dans ce cas… ». A décrit ce qu'il voit,
B lit et traduit, A agit. Trois erreurs et ça explose. Généré
procéduralement : aucun contenu à écrire, juste des règles combinables.

**Pourquoi au téléphone.** C'est *le* jeu où la voix est le mécanisme. Sans
parler, il est littéralement injouable — et le stress fait crier, rire et
s'engueuler gentiment.

**Technique.** Temps réel léger (pas de simulation physique : un état + un
chrono). Asymétrie totale : `public_state` renvoie le boîtier à A et le manuel
à B. C'est exactement ce que le moteur sait déjà faire.

**Sur téléphone.** Que du tap. Zéro dextérité.

**Coût.** M — le risque est le générateur de casse-têtes : il doit rester
toujours solvable. À borner par des tests.

**Pourquoi ce n'est pas l'un des trois.** C'est le premier jeu **coopératif** :
vous gagnez ou perdez ensemble. Aucun des trois autres ne fait ça.

---

## 2. Le funambule — précision, temps réel

**Le pitch.** Ton avatar avance sur un fil. Toi tu gères l'équilibre, ton duo
gère le vent.

**Une manche.** A tient l'équilibre au doigt (le personnage penche, on
compense) sur un parcours pixel. B voit *devant* — les rafales et les obstacles
qui arrivent, que A ne voit pas — et doit les annoncer à temps. Puis on
échange. Le meilleur temps cumulé gagne.

**Pourquoi au téléphone.** B est littéralement les yeux de A. L'info n'existe
que dans la voix.

**Technique.** Temps réel, serveur autoritaire comme l'arène. Redaction : A ne
reçoit pas ce qui est à venir, B ne reçoit pas l'état d'équilibre fin.

**Sur téléphone.** Un doigt qui glisse à gauche/droite. Parfait au pouce.

**Coût.** M — le feeling de l'équilibre est à régler à la main pour que ce soit
tendu sans être frustrant.

**Pourquoi ce n'est pas l'un des trois.** C'est de la précision motrice
asymétrique, pas du tir ni de la déduction.

---

## 3. Sabotage — intelligence, tour par tour ★ le meilleur rapport qualité/effort

**Le pitch.** Vous construisez la même machine à deux. L'un de vous ment.

**Une manche.** Une grille pixel : des tuyaux à raccorder d'un bout à l'autre.
Chacun voit **la moitié** du plan et pose des pièces à tour de rôle en
décrivant ce qu'il place. Une fois par partie, chacun a le droit de **mentir
une seule fois**. À la fin, on lance le fluide : si ça coule, vous marquez tous
les deux ; sinon, chacun accuse l'autre d'avoir menti à ce coup-là.

**Pourquoi au téléphone.** Toute la partie est une conversation où il faut
décider quand faire confiance. Le mensonge autorisé transforme une coop en
poker.

**Technique.** Tour par tour pur — un `BaseEngine` avec des `@action`, moitié de
grille masquée dans `public_state`. Aucun temps réel.

**Coût.** S/M — la grille est simple, le générateur trivial.

**Pourquoi ce n'est pas l'un des trois.** Il y a un plateau partagé et une
mécanique sociale de confiance ; aucun secret numérique à percer.

---

## 4. Miroir — créatif, tour par tour

**Le pitch.** Tu dessines, ton duo doit dessiner la même chose. Sans jamais voir
ton dessin.

**Une manche.** A dessine librement sur une grille pixel 16×16 (c'est du pixel
art, donc tout dessin est « joli »). A décrit à voix haute pendant que B tente
de reproduire. À la révélation, les deux grilles se superposent : le score,
c'est le pourcentage de pixels identiques. Puis on échange.

**Pourquoi au téléphone.** C'est un exercice de langage pur — « troisième
rangée, deux cases à gauche du centre ». Vous développerez vite votre propre
vocabulaire, et c'est ça qui est drôle.

**Technique.** Tour par tour. `public_state` cache simplement la grille de
l'autre jusqu'à la révélation. Très proche du contrat existant.

**Coût.** S — un éditeur pixel et un comparateur. Le moins risqué de la liste.

**Pourquoi ce n'est pas l'un des trois.** Rien à deviner : c'est de
l'expression et de la communication.

---

## 5. Le gardien — précision + déduction, temps réel court

**Le pitch.** Cinq portes, une clé. L'un pousse, l'autre bloque.

**Une manche.** B voit cinq portes et doit choisir laquelle franchir en tapant
au bon moment (une barre qui défile — c'est du timing). A voit **quelle porte
est piégée** mais ne peut bloquer qu'une porte par manche. Bluff, contre-bluff,
et il faut être précis au doigt. Trois manches chacun.

**Pourquoi au téléphone.** Le bluff a besoin de la voix : A a intérêt à mentir
sur la porte piégée, B doit entendre l'hésitation.

**Technique.** Temps réel très léger (un chrono + un état). Asymétrie forte.

**Sur téléphone.** Un tap, au bon moment. Idéal.

**Coût.** S/M.

**Pourquoi ce n'est pas l'un des trois.** Mélange timing et bluff — aucun des
trois n'a de composante de bluff.

---

## 6. Radio — simple, deux minutes

**Le pitch.** Trouve la fréquence de ton duo. À l'aveugle, à l'oreille.

**Une manche.** Chacun a un cadran. B tourne le sien pour trouver la fréquence
secrète de A ; le seul retour, c'est A qui dit « ça grésille plus » ou « ça
grésille moins » — mais A voit une **barre de signal** et B voit un cadran sans
chiffres. Pas de nombres à l'écran, juste une sensation.

**Pourquoi au téléphone.** Il n'y a aucune donnée chiffrée à échanger — que du
qualitatif à la voix.

**Technique.** Tour par tour, minuscule.

**Coût.** S — le plus rapide à livrer.

**Pourquoi ce n'est pas Nombre juste.** Justement : aucun nombre n'est jamais
affiché ni saisi. C'est analogique, au ressenti, et ça se joue en deux minutes.

---

## Recommandation

- **Le meilleur prochain jeu : Désamorçage.** C'est celui qui manque
  vraiment — le premier coopératif, celui où la voix *est* la manette, et le
  plus mémorable à deux. C'est aussi le plus ambitieux : compter M.
- **Le meilleur pas cher : Miroir.** Coût S, aucun risque technique, et il
  produit des souvenirs (vos dessins ratés se gardent). Bon candidat pour
  livrer vite entre deux gros morceaux.

Sabotage est le meilleur compromis des deux si tu n'en veux qu'un seul.
