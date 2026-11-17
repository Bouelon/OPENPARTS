// Cale de porte en biseau (version 1.0.0). Licence : CC0-1.0.
longueur = 90;
hauteur = 18;
largeur = 35;

rotate([90, 0, 0])
    translate([0, 0, -largeur])
        linear_extrude(largeur)
            polygon([[0, 0], [longueur, 0], [longueur, hauteur], [0, 1.5]]);
