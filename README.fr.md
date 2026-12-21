# RF Remotes pour Home Assistant

*[English version](README.md)*

Pilotez les **modules de volets LoraTap 868 MHz** depuis Home Assistant, via un
nœud ESPHome équipé d'une radio RFM69HCW. Plus aucun code à copier dans le
YAML : vous donnez le **code de la télécommande** (`LT-xxxx-…`) et chaque canal
de la télécommande devient un volet (Monter / Stop / Descendre) dans Home
Assistant.

| Élément | Rôle | Dossier |
|---|---|---|
| Intégration **RF Remotes** (HACS) | Crée les télécommandes virtuelles et les volets, envoie les commandes via ESPHome | [`custom_components/rf_remotes`](custom_components/rf_remotes) |
| Module complémentaire **RF Studio** | Page dans la barre latérale : enregistrer une télécommande avec une clé RTL-SDR, ou coller son code, puis l'ajouter | [`rf_studio`](rf_studio) |
| Composant ESPHome **rfm69_ook** | Pilote le RFM69HCW (FSK/OOK, mode continu, précision µs) | [`components/rfm69_ook`](components/rfm69_ook) |
| **RF Studio** pour Windows | Trouve le code d'une télécommande avec une clé RTL-SDR sur un PC | [`pc`](pc) |

## Matériel

- Un **ESP32** (testé : ESP32-S3) et un module **RFM69HCW 868 MHz**, avec une
  antenne filaire de 8,2 cm.
- Pour lire une fois le code d'une télécommande : une clé **RTL-SDR**, sur la
  machine Home Assistant ou sur un PC Windows.
- Home Assistant 2024.6 ou plus récent, avec ESPHome.

## Installation

### 1. Le nœud ESPHome

Créez un nœud à partir de [`esphome/rf-gateway.yaml`](esphome/rf-gateway.yaml) :
il récupère le composant `rfm69_ook` dans ce dépôt et déclare l'action
`rf_send` utilisée par RF Remotes. Adaptez les broches, installez-le et
ajoutez-le dans Home Assistant (Paramètres > Appareils et services > ESPHome).

Vous avez déjà un nœud ? Ajoutez-lui ces deux blocs :

```yaml
external_components:
  - source: github://ramoffsil/rf-remotes
    components: [rfm69_ook]

api:
  actions:
    - action: rf_send
      variables:
        pulses: int[]
      then:
        - lambda: |-
            id(rfm69)->send_raw(pulses, 1, 0);
```

### 2. L'intégration RF Remotes (HACS)

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ramoffsil&repository=rf-remotes&category=integration)

Ou : HACS > ⋮ > Dépôts personnalisés > `https://github.com/ramoffsil/rf-remotes`,
type **Intégration** > Ajouter, puis téléchargez **RF Remotes** et redémarrez
Home Assistant.

<details><summary>Installation manuelle</summary>

Copiez `custom_components/rf_remotes` dans `/config/custom_components/` puis
redémarrez Home Assistant.
</details>

### 3. Le module RF Studio (facultatif, recommandé)

[![Ajouter le dépôt](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Framoffsil%2Frf-remotes)

Ou : Paramètres > Modules complémentaires > Boutique > ⋮ > Dépôts > ajoutez
`https://github.com/ramoffsil/rf-remotes`. Installez **RF Studio**, démarrez-le et
activez **Afficher dans la barre latérale**. (Home Assistant OS ou Supervised.)

## Ajouter une télécommande

1. **Obtenir son code**, au choix :
   - **Page RF Studio dans Home Assistant**, clé RTL-SDR branchée sur la machine
     Home Assistant : cliquez sur *Record*, appuyez 2 ou 3 fois sur PAUSE.
   - **RF Studio pour Windows** ([`pc`](pc)), clé sur le PC : cliquez sur
     *RECORD*, appuyez 3 fois sur PAUSE quand la fenêtre le demande, cliquez
     sur *Copy*.

   ![RF Studio pour Windows](docs/images/pc-app.png)

2. **L'ajouter** : sur la page RF Studio, collez le code dans *2. Remote code*,
   donnez un nom, choisissez l'émetteur (`esphome.<nœud>_rf_send`), cochez les
   canaux utilisés, puis *Add to Home Assistant*.

   ![Où coller le code](docs/images/ha-where-to-paste.png)

   Sans le module : Paramètres > Appareils et services > Ajouter une
   intégration > **RF Remotes**, mêmes champs.

Un appareil est créé avec un volet par canal. Utilisez-les dans vos tableaux de
bord, automatisations et scripts (`cover.open_cover`, `cover.close_cover`,
`cover.stop_cover`).

Un code ressemble à `LT-A218-8432-21FC-3E56-7CCF-A20E-7EA0` : un seul code
couvre tous les canaux d'une télécommande. Tirets et majuscules sont
indifférents ; un code mal recopié est refusé grâce à ses chiffres de contrôle.

## Remarques

- Les volets ne renvoient pas leur état : l'état affiché est la dernière
  commande envoyée.
- Si un volet rate parfois une commande : *Configurer* l'intégration >
  appuis par commande = 2.
- Protocole : télécommandes LoraTap 868 MHz, 2-FSK, 868,36 MHz, ±20 kHz,
  210,5 µs/bit, code fixe (pas de code tournant), trame de 319 bits envoyée
  deux fois.
- Les autres appareils (Livolo 433 MHz, CC1101…) ne sont pas encore pris en
  charge : contributions bienvenues.

## Licence

MIT — voir [LICENSE](LICENSE). Le logiciel Windows utilise
[rtl_433](https://github.com/merbanan/rtl_433) (GPL-2.0), téléchargé à part.
