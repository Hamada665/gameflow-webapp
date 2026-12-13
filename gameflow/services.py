"""Business rules of GAMEFLOW.

Every function runs inside the current request transaction and either
commits everything or nothing: a shipment that lacks stock leaves no
half-written movement behind.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from .db import execute, get_db, query

ORDER_STATUSES = ["En préparation", "Précommande", "Expédiée", "Livrée", "Annulée"]
SUPPLY_STATUSES = ["En cours", "Partiellement reçu", "Reçu"]
DELIVERY_DAYS = 2  # planned delivery = shipping date + 2 days


class BusinessError(Exception):
    """A rule of the business was broken; the message is shown to the user."""


# ---------------------------------------------------------------- parsing helpers
def to_int(value, field, minimum=None):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise BusinessError(f"{field} : nombre entier attendu.")
    if minimum is not None and number < minimum:
        raise BusinessError(f"{field} : la valeur doit être au moins {minimum}.")
    return number


def to_money(value, field):
    try:
        amount = Decimal(str(value).replace(",", ".").replace("€", "").replace(" ", "").strip())
    except (InvalidOperation, AttributeError):
        raise BusinessError(f"{field} : montant invalide.")
    if amount < 0:
        raise BusinessError(f"{field} : le montant ne peut pas être négatif.")
    return amount.quantize(Decimal("0.01"))


def to_date(value, field):
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise BusinessError(f"{field} : date invalide (format AAAA-MM-JJ).")


def require(value, field):
    value = (value or "").strip()
    if not value:
        raise BusinessError(f"{field} est obligatoire.")
    return value


def parse_lines(product_ids, quantities, prices, price_label="Prix"):
    """Turn the parallel form lists of an order/supply into clean lines."""
    lines, seen = [], set()
    for pid, qty, price in zip(product_ids, quantities, prices):
        if not str(pid).strip():
            continue
        pid = to_int(pid, "Produit")
        if pid in seen:
            raise BusinessError("Un même produit ne peut apparaître qu'une fois (clé primaire composée).")
        seen.add(pid)
        lines.append((pid, to_int(qty, "Quantité", 1), to_money(price, price_label)))
    if not lines:
        raise BusinessError("Ajoutez au moins une ligne (cardinalité 1,n).")
    return lines


# ---------------------------------------------------------------- stock helpers
def _stock_row(product_id, warehouse_id, lock=True):
    return query(
        "SELECT idStock, quantiteDisponible FROM STOCK WHERE idProduit = %s AND idEntrepot = %s"
        + (" FOR UPDATE" if lock else ""),
        (product_id, warehouse_id), one=True,
    )


def _move_stock(product_id, warehouse_id, quantity, kind, reason, when):
    """Apply one stock movement and record it in MOUVEMENT_STOCK."""
    row = _stock_row(product_id, warehouse_id)
    if kind == "Entrée":
        if row is None:
            row = execute(
                "INSERT INTO STOCK (quantiteDisponible, idProduit, idEntrepot) VALUES (0, %s, %s) "
                "RETURNING idStock, quantiteDisponible",
                (product_id, warehouse_id), returning=True,
            )
        new_qty = row["quantitedisponible"] + quantity
    else:
        available = row["quantitedisponible"] if row else 0
        if row is None or available < quantity:
            name = query("SELECT nomProduit FROM PRODUIT WHERE idProduit = %s", (product_id,), one=True)
            raise BusinessError(
                f"Stock insuffisant pour « {name['nomproduit'] if name else product_id} » "
                f"dans cet entrepôt ({available} disponible(s), {quantity} demandé(s))."
            )
        new_qty = available - quantity
    execute("UPDATE STOCK SET quantiteDisponible = %s WHERE idStock = %s", (new_qty, row["idstock"]))
    execute(
        "INSERT INTO MOUVEMENT_STOCK (dateMouvement, typeMouvement, quantiteMouvement, motifMouvement, idStock) "
        "VALUES (%s, %s, %s, %s, %s)",
        (when, kind, quantity, reason, row["idstock"]),
    )
    return new_qty


def adjust_stock(product_id, warehouse_id, delta, reason, when=None):
    """Manual inventory correction (+ or -)."""
    if delta == 0:
        raise BusinessError("L'ajustement doit être différent de 0.")
    reason = require(reason, "Le motif")
    kind = "Entrée" if delta > 0 else "Sortie"
    new_qty = _move_stock(product_id, warehouse_id, abs(delta), kind, reason, when or date.today())
    get_db().commit()
    return new_qty


# ---------------------------------------------------------------- orders
def create_order(client_id, order_date, status, lines):
    if status not in ("En préparation", "Précommande"):
        raise BusinessError("Une nouvelle commande est « En préparation » ou en « Précommande ».")
    if query("SELECT 1 FROM CLIENT WHERE idClient = %s", (client_id,), one=True) is None:
        raise BusinessError("Client inexistant (intégrité référentielle).")
    row = execute(
        "INSERT INTO COMMANDE (dateCommande, statutCommande, idClient) VALUES (%s, %s, %s) RETURNING idCommande",
        (order_date, status, client_id), returning=True,
    )
    order_id = row["idcommande"]
    for pid, qty, price in lines:
        execute(
            "INSERT INTO LIGNE_COMMANDE (idCommande, idProduit, quantiteCommande, prixVenteUnitaire) "
            "VALUES (%s, %s, %s, %s)",
            (order_id, pid, qty, price),
        )
    get_db().commit()
    return order_id


def _order(order_id, lock=True):
    order = query(
        "SELECT * FROM COMMANDE WHERE idCommande = %s" + (" FOR UPDATE" if lock else ""),
        (order_id,), one=True,
    )
    if order is None:
        raise BusinessError("Commande introuvable.")
    return order


def ship_order(order_id, warehouse_id, ship_date=None):
    """Ship a whole order from one warehouse: stock out + delivery record."""
    order = _order(order_id)
    if order["statutcommande"] not in ("En préparation", "Précommande"):
        raise BusinessError(f"Impossible d'expédier une commande « {order['statutcommande']} ».")
    ship_date = ship_date or date.today()
    lines = query("SELECT idProduit, quantiteCommande FROM LIGNE_COMMANDE WHERE idCommande = %s", (order_id,))
    for line in lines:
        _move_stock(line["idproduit"], warehouse_id, line["quantitecommande"], "Sortie",
                    f"Expédition commande n°{order_id}", ship_date)
    execute(
        "INSERT INTO LIVRAISON (dateExpedition, datePrevue, dateEffective, statutLivraison, idCommande) "
        "VALUES (%s, %s, NULL, 'En cours', %s)",
        (ship_date, ship_date + timedelta(days=DELIVERY_DAYS), order_id),
    )
    execute("UPDATE COMMANDE SET statutCommande = 'Expédiée' WHERE idCommande = %s", (order_id,))
    get_db().commit()


def deliver_order(order_id, delivery_date=None):
    order = _order(order_id)
    if order["statutcommande"] != "Expédiée":
        raise BusinessError("Seule une commande expédiée peut être marquée livrée.")
    delivery_date = delivery_date or date.today()
    shipment = query("SELECT dateExpedition FROM LIVRAISON WHERE idCommande = %s", (order_id,), one=True)
    if shipment and shipment["dateexpedition"] and delivery_date < shipment["dateexpedition"]:
        raise BusinessError("La date de livraison ne peut pas précéder la date d'expédition.")
    execute(
        "UPDATE LIVRAISON SET dateEffective = %s, statutLivraison = 'Livrée' WHERE idCommande = %s",
        (delivery_date, order_id),
    )
    execute("UPDATE COMMANDE SET statutCommande = 'Livrée' WHERE idCommande = %s", (order_id,))
    get_db().commit()


def cancel_order(order_id):
    order = _order(order_id)
    if order["statutcommande"] not in ("En préparation", "Précommande"):
        raise BusinessError("Une commande expédiée ou livrée ne peut plus être annulée.")
    execute("UPDATE COMMANDE SET statutCommande = 'Annulée' WHERE idCommande = %s", (order_id,))
    get_db().commit()


# ---------------------------------------------------------------- supplies
def create_supply(supplier_id, supply_date, lines):
    if query("SELECT 1 FROM FOURNISSEUR WHERE idFournisseur = %s", (supplier_id,), one=True) is None:
        raise BusinessError("Fournisseur inexistant (intégrité référentielle).")
    row = execute(
        "INSERT INTO APPROVISIONNEMENT (dateApprovisionnement, statutApprovisionnement, idFournisseur) "
        "VALUES (%s, 'En cours', %s) RETURNING idApprovisionnement",
        (supply_date, supplier_id), returning=True,
    )
    supply_id = row["idapprovisionnement"]
    for pid, qty, price in lines:
        execute(
            "INSERT INTO LIGNE_APPROVISIONNEMENT "
            "(idApprovisionnement, idProduit, quantiteCommande, quantiteRecue, prixAchatUnitaire) "
            "VALUES (%s, %s, %s, 0, %s)",
            (supply_id, pid, qty, price),
        )
    get_db().commit()
    return supply_id


def receive_supply(supply_id, received, warehouse_id, when=None):
    """Record received quantities: stock in + updated supply status.

    received: {idProduit: quantity received now}
    """
    supply = query(
        "SELECT * FROM APPROVISIONNEMENT WHERE idApprovisionnement = %s FOR UPDATE", (supply_id,), one=True
    )
    if supply is None:
        raise BusinessError("Approvisionnement introuvable.")
    if supply["statutapprovisionnement"] == "Reçu":
        raise BusinessError("Cet approvisionnement est déjà entièrement reçu.")
    when = when or date.today()
    lines = {
        l["idproduit"]: l for l in query(
            "SELECT * FROM LIGNE_APPROVISIONNEMENT WHERE idApprovisionnement = %s", (supply_id,))
    }
    total_now = 0
    for pid, qty in received.items():
        if qty == 0:
            continue
        line = lines.get(pid)
        if line is None:
            raise BusinessError("Produit absent de cet approvisionnement.")
        remaining = line["quantitecommande"] - line["quantiterecue"]
        if qty > remaining:
            raise BusinessError(f"Quantité reçue trop élevée : il reste {remaining} unité(s) à recevoir.")
        execute(
            "UPDATE LIGNE_APPROVISIONNEMENT SET quantiteRecue = quantiteRecue + %s "
            "WHERE idApprovisionnement = %s AND idProduit = %s",
            (qty, supply_id, pid),
        )
        _move_stock(pid, warehouse_id, qty, "Entrée", f"Réception approvisionnement n°{supply_id}", when)
        total_now += qty
    if total_now == 0:
        raise BusinessError("Indiquez au moins une quantité reçue.")
    left = query(
        "SELECT SUM(quantiteCommande - quantiteRecue) AS reste FROM LIGNE_APPROVISIONNEMENT "
        "WHERE idApprovisionnement = %s", (supply_id,), one=True,
    )["reste"]
    status = "Reçu" if left == 0 else "Partiellement reçu"
    execute(
        "UPDATE APPROVISIONNEMENT SET statutApprovisionnement = %s WHERE idApprovisionnement = %s",
        (status, supply_id),
    )
    get_db().commit()
    return status
