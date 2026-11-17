// Trou fraisé pour vis à tête conique, percé selon l'axe Y depuis y = 0.
module trou_fraise(d, epaisseur) {
    rotate([-90, 0, 0]) {
        translate([0, 0, -0.01]) cylinder(d = d + 0.4, h = epaisseur + 0.02);
        translate([0, 0, -0.01]) cylinder(d1 = d * 2.1, d2 = d + 0.4, h = d * 0.6);
    }
}
