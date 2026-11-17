// Boîte paramétrique avec couvercle emboîtant. Licence : MIT.
longueur = 60;      // intérieur, mm
largeur = 40;
hauteur = 25;
paroi = 1.6;
jeu = 0.2;          // jeu d'emboîtement, mm
texte = "OPENPARTS";

fond = 1.2;
rebord = 4;         // hauteur de la lèvre du couvercle
$fn = 32;

ext_l = longueur + 2 * paroi;
ext_w = largeur + 2 * paroi;

module boite() {
    difference() {
        cube([ext_l, ext_w, hauteur + fond]);
        translate([paroi, paroi, fond]) cube([longueur, largeur, hauteur + 1]);
    }
}

module couvercle() {
    difference() {
        union() {
            cube([ext_l, ext_w, fond]);
            // lèvre qui s'emboîte dans la boîte
            translate([paroi + jeu, paroi + jeu, fond])
                difference() {
                    cube([longueur - 2 * jeu, largeur - 2 * jeu, rebord]);
                    translate([paroi, paroi, -1])
                        cube([longueur - 2 * jeu - 2 * paroi, largeur - 2 * jeu - 2 * paroi, rebord + 2]);
                }
        }
        if (len(texte) > 0)
            translate([ext_l / 2, ext_w / 2, -0.01])
                mirror([1, 0, 0])
                    linear_extrude(0.6)
                        resize([min(longueur - 6, len(texte) * 6), 0], auto = true)
                            text(texte, size = 6, halign = "center", valign = "center");
    }
}

boite();
translate([0, ext_w + 8, 0]) couvercle();
