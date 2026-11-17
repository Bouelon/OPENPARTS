// Crochet mural à visser. Licence : CC-BY-SA-4.0.
include <vis.scad>

largeur = 24;       // [15:40]
profondeur = 35;    // [20:70]
diametre_vis = 4;   // [3, 3.5, 4, 5]
epaisseur = 5;      // [3:8]

hauteur_plaque = 70;
hauteur_crochet = 22;
$fn = 48;

module plaque() {
    difference() {
        cube([largeur, epaisseur, hauteur_plaque]);
        for (z = [hauteur_plaque - 12, 24])
            translate([largeur / 2, 0, z])
                trou_fraise(diametre_vis, epaisseur);
    }
}

module crochet() {
    // bras horizontal
    cube([largeur, profondeur, epaisseur]);
    // bec relevé
    translate([0, profondeur - epaisseur, 0])
        cube([largeur, epaisseur, hauteur_crochet]);
}

plaque();
crochet();
