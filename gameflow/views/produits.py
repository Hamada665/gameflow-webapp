"""Catalogue: products, pictures, platform compatibility."""
import zlib

from flask import (Blueprint, Response, abort, flash, redirect, render_template,
                   request, url_for)

from ..db import commit, execute, query, rollback
from ..services import BusinessError, require, to_int, to_money
from ..sprites import sprite_svg

bp = Blueprint("produits", __name__, url_prefix="/produits")

ALLOWED_IMAGES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
SORTS = {
    "nom": "P.nomProduit",
    "prix_asc": "P.prixVente ASC",
    "prix_desc": "P.prixVente DESC",
    "stock": "stock_total ASC",
}


def _lookups():
    return (
        query("SELECT * FROM CATEGORIE ORDER BY idCategorie"),
        query("SELECT * FROM PLATEFORME ORDER BY idPlateforme"),
    )


@bp.route("/")
def index():
    categories, platforms = _lookups()
    cat = request.args.get("categorie", type=int)
    plat = request.args.get("plateforme", type=int)
    q = request.args.get("q", "").strip()
    sort = request.args.get("tri", "nom")
    where, params = [], []
    if cat:
        where.append("P.idCategorie = %s")
        params.append(cat)
    if plat:
        where.append("P.idProduit IN (SELECT idProduit FROM COMPATIBLE WHERE idPlateforme = %s)")
        params.append(plat)
    if q:
        where.append("(P.nomProduit ILIKE %s OR P.descriptionProduit ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    sql = f"""SELECT P.*, CA.nomCategorie,
                     COALESCE((SELECT SUM(quantiteDisponible) FROM STOCK S WHERE S.idProduit = P.idProduit), 0)
                       AS stock_total,
                     (SELECT STRING_AGG(PL.nomPlateforme, ', ' ORDER BY PL.idPlateforme)
                        FROM COMPATIBLE CO JOIN PLATEFORME PL ON PL.idPlateforme = CO.idPlateforme
                       WHERE CO.idProduit = P.idProduit) AS plateformes,
                     EXISTS (SELECT 1 FROM APP_IMAGE_PRODUIT I WHERE I.idProduit = P.idProduit) AS has_photo
              FROM PRODUIT P JOIN CATEGORIE CA ON CA.idCategorie = P.idCategorie
              {('WHERE ' + ' AND '.join(where)) if where else ''}
              ORDER BY {SORTS.get(sort, SORTS['nom'])}"""
    return render_template(
        "produits/index.html", products=query(sql, params), categories=categories, platforms=platforms,
        cat=cat, plat=plat, q=q, sort=sort,
    )


@bp.route("/<int:product_id>")
def detail(product_id):
    product = query(
        """SELECT P.*, CA.nomCategorie FROM PRODUIT P JOIN CATEGORIE CA ON CA.idCategorie = P.idCategorie
           WHERE P.idProduit = %s""", (product_id,), one=True,
    )
    if product is None:
        abort(404)
    platforms = query(
        """SELECT PL.* FROM COMPATIBLE CO JOIN PLATEFORME PL ON PL.idPlateforme = CO.idPlateforme
           WHERE CO.idProduit = %s ORDER BY PL.idPlateforme""", (product_id,),
    )
    stock = query(
        """SELECT E.idEntrepot, E.nomEntrepot, E.villeEntrepot, COALESCE(S.quantiteDisponible, 0) AS qte
           FROM ENTREPOT E LEFT JOIN STOCK S ON S.idEntrepot = E.idEntrepot AND S.idProduit = %s
           ORDER BY E.idEntrepot""", (product_id,),
    )
    sales = query(
        """SELECT COALESCE(SUM(LC.quantiteCommande), 0) AS qte,
                  COALESCE(SUM(LC.quantiteCommande * LC.prixVenteUnitaire), 0) AS ca
           FROM LIGNE_COMMANDE LC JOIN COMMANDE C ON C.idCommande = LC.idCommande
           WHERE LC.idProduit = %s AND C.statutCommande <> 'Annulée'""", (product_id,), one=True,
    )
    supplies = query(
        """SELECT A.idApprovisionnement, A.dateApprovisionnement, A.statutApprovisionnement,
                  F.nomFournisseur, LA.quantiteCommande, LA.quantiteRecue, LA.prixAchatUnitaire
           FROM LIGNE_APPROVISIONNEMENT LA
           JOIN APPROVISIONNEMENT A ON A.idApprovisionnement = LA.idApprovisionnement
           JOIN FOURNISSEUR F ON F.idFournisseur = A.idFournisseur
           WHERE LA.idProduit = %s ORDER BY A.dateApprovisionnement DESC""", (product_id,),
    )
    has_photo = query("SELECT 1 FROM APP_IMAGE_PRODUIT WHERE idProduit = %s", (product_id,), one=True)
    total = sum(s["qte"] for s in stock)
    margin = None
    if supplies:
        last_cost = supplies[0]["prixachatunitaire"]
        margin = product["prixvente"] - last_cost
    return render_template(
        "produits/detail.html", p=product, platforms=platforms, stock=stock, total=total, sales=sales,
        supplies=supplies, has_photo=has_photo, margin=margin,
    )


@bp.route("/<int:product_id>/image")
def image(product_id):
    """Uploaded photo if any, otherwise the generated pixel sprite.

    One single query, and an ETag + one-day browser cache: the catalogue
    no longer hits the database 41 times on every visit.
    """
    row = query(
        """SELECT P.nomProduit, P.idCategorie, I.typeMime, I.contenu,
                  EXTRACT(EPOCH FROM I.dateAjout)::bigint AS version
           FROM PRODUIT P LEFT JOIN APP_IMAGE_PRODUIT I ON I.idProduit = P.idProduit
           WHERE P.idProduit = %s""", (product_id,), one=True,
    )
    if row is None:
        abort(404)
    use_photo = row["contenu"] is not None and request.args.get("sprite") is None
    etag = f"p{product_id}-{row['version']}" if use_photo else \
        f"s{product_id}-{zlib.crc32((row['nomproduit'] + str(row['idcategorie'])).encode())}"
    if request.if_none_match.contains(etag):
        return Response(status=304, headers={"ETag": f'"{etag}"'})
    if use_photo:
        resp = Response(bytes(row["contenu"]), mimetype=row["typemime"])
    else:
        resp = Response(sprite_svg(product_id, row["nomproduit"], row["idcategorie"]), mimetype="image/svg+xml")
    resp.set_etag(etag)
    resp.headers["Cache-Control"] = "private, max-age=86400"
    return resp


def _save_form(product_id=None):
    f = request.form
    values = (
        require(f.get("nomProduit"), "Le nom"),
        (f.get("descriptionProduit") or "").strip() or None,
        to_money(f.get("prixVente"), "Prix de vente"),
        float(to_money(f.get("poidsProduit") or 0, "Poids")),
        to_int(f.get("stockMinimum") or 0, "Stock minimum", 0),
        to_int(f.get("idCategorie"), "Catégorie"),
    )
    platform_ids = [to_int(x, "Plateforme") for x in f.getlist("plateformes")]
    if not platform_ids:
        raise BusinessError("Choisissez au moins une plateforme (cardinalité 1,n de Compatible).")
    if product_id is None:
        product_id = execute(
            """INSERT INTO PRODUIT (nomProduit, descriptionProduit, prixVente, poidsProduit, stockMinimum, idCategorie)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING idProduit""", values, returning=True,
        )["idproduit"]
    else:
        execute(
            """UPDATE PRODUIT SET nomProduit = %s, descriptionProduit = %s, prixVente = %s, poidsProduit = %s,
               stockMinimum = %s, idCategorie = %s WHERE idProduit = %s""", (*values, product_id),
        )
        execute("DELETE FROM COMPATIBLE WHERE idProduit = %s", (product_id,))
    for pid in platform_ids:
        execute("INSERT INTO COMPATIBLE (idProduit, idPlateforme) VALUES (%s, %s)", (product_id, pid))

    upload = request.files.get("photo")
    if upload and upload.filename:
        if upload.mimetype not in ALLOWED_IMAGES:
            raise BusinessError("Format d'image non accepté (PNG, JPEG, WEBP ou GIF).")
        execute(
            """INSERT INTO APP_IMAGE_PRODUIT (idProduit, typeMime, contenu) VALUES (%s, %s, %s)
               ON CONFLICT (idProduit) DO UPDATE SET typeMime = EXCLUDED.typeMime,
               contenu = EXCLUDED.contenu, dateAjout = NOW()""",
            (product_id, upload.mimetype, upload.read()),
        )
    if f.get("supprimer_photo"):
        execute("DELETE FROM APP_IMAGE_PRODUIT WHERE idProduit = %s", (product_id,))
    commit()
    return product_id


@bp.route("/nouveau", methods=["GET", "POST"])
def create():
    categories, platforms = _lookups()
    if request.method == "POST":
        try:
            product_id = _save_form()
            flash("Produit ajouté au catalogue.", "success")
            return redirect(url_for("produits.detail", product_id=product_id))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
    selected = [int(x) for x in request.form.getlist("plateformes") if x.isdigit()]
    return render_template("produits/form.html", p=request.form, categories=categories, platforms=platforms,
                           selected=selected, title="Nouveau produit")


@bp.route("/<int:product_id>/modifier", methods=["GET", "POST"])
def edit(product_id):
    categories, platforms = _lookups()
    product = query("SELECT * FROM PRODUIT WHERE idProduit = %s", (product_id,), one=True)
    if product is None:
        abort(404)
    selected = [r["idplateforme"] for r in query("SELECT idPlateforme FROM COMPATIBLE WHERE idProduit = %s",
                                                (product_id,))]
    if request.method == "POST":
        try:
            _save_form(product_id)
            flash("Produit modifié.", "success")
            return redirect(url_for("produits.detail", product_id=product_id))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
            product = request.form
            selected = [int(x) for x in request.form.getlist("plateformes") if x.isdigit()]
    has_photo = query("SELECT 1 FROM APP_IMAGE_PRODUIT WHERE idProduit = %s", (product_id,), one=True)
    return render_template("produits/form.html", p=product, categories=categories, platforms=platforms,
                           selected=selected, title="Modifier le produit", product_id=product_id,
                           has_photo=has_photo)


@bp.route("/<int:product_id>/supprimer", methods=["POST"])
def delete(product_id):
    # Compatibility rows and the photo belong to the product; sales/stock history protect it
    execute("DELETE FROM APP_IMAGE_PRODUIT WHERE idProduit = %s", (product_id,))
    execute("DELETE FROM COMPATIBLE WHERE idProduit = %s", (product_id,))
    execute("DELETE FROM PRODUIT WHERE idProduit = %s", (product_id,))
    commit()
    flash("Produit supprimé.", "success")
    return redirect(url_for("produits.index"))


@bp.route("/compatibilites")
def compatibility():
    platforms = query("SELECT * FROM PLATEFORME ORDER BY idPlateforme")
    cat = request.args.get("categorie", type=int, default=2)
    categories = query("SELECT * FROM CATEGORIE ORDER BY idCategorie")
    products = query(
        """SELECT P.idProduit, P.nomProduit, P.idCategorie, P.prixVente,
                  ARRAY(SELECT idPlateforme FROM COMPATIBLE C WHERE C.idProduit = P.idProduit) AS plats
           FROM PRODUIT P WHERE (%s = 0 OR P.idCategorie = %s) ORDER BY P.nomProduit""", (cat, cat),
    )
    counts = {p["idplateforme"]: sum(1 for x in products if p["idplateforme"] in x["plats"]) for p in platforms}
    return render_template("produits/compatibilites.html", platforms=platforms, products=products,
                           categories=categories, cat=cat, counts=counts)
