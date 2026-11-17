// Cale de porte en biseau. Licence : CC0-1.0.
longueur = 90;   // [50:150] longueur, mm
largeur = 35;    // [20:60] largeur, mm
hauteur = 18;    // [8:30] hauteur du talon, mm
stries = true;   // stries antidérapantes

pas_stries = 6;
profondeur_stries = 0.8;

module biseau() {
    rotate([90, 0, 0])
        translate([0, 0, -largeur])
            linear_extrude(largeur)
                polygon([[0, 0], [longueur, 0], [longueur, hauteur], [0, 1.5]]);
}

difference() {
    biseau();
    if (stries)
        for (x = [pas_stries : pas_stries : longueur - pas_stries])
            translate([x, -1, -0.01])
                cube([2, largeur + 2, profondeur_stries]);
}
