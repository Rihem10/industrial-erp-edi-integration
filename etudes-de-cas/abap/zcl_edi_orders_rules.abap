"! <p>Règles de contrôle d'un ORDERS entrant chez INDUSPARTS</p>
"! Reprend les règles RG-06, RG-07, RG-08 et RG-12 des spécifications
"! fonctionnelles (documentation/functional_specifications.md, §7),
"! déjà implémentées en Python dans src/validation.py.
"!
"! ÉTUDE DE CAS - code illustratif écrit pour un portfolio.
"! Il n'a été ni compilé ni exécuté dans un système SAP.
CLASS zcl_edi_orders_rules DEFINITION
  PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    TYPES:
      BEGIN OF ty_item,
        posex      TYPE c LENGTH 6,      " n° de poste du client (E1EDP01-POSEX)
        cust_matnr TYPE c LENGTH 35,     " article client (E1EDP19, qualifiant 001)
        menge      TYPE p LENGTH 13 DECIMALS 3,  " quantité (E1EDP01-MENGE)
        req_date   TYPE d,               " date souhaitée (E1EDP20-EDATU)
      END OF ty_item,
      tt_items TYPE STANDARD TABLE OF ty_item WITH EMPTY KEY,

      BEGIN OF ty_error,
        posex TYPE c LENGTH 6,
        code  TYPE c LENGTH 11,          " codes du catalogue d'erreurs (§9)
        text  TYPE string,
      END OF ty_error,
      tt_errors TYPE STANDARD TABLE OF ty_error WITH EMPTY KEY.

    "! Délai minimal de livraison du fournisseur, en jours calendaires (§4.3)
    CONSTANTS c_min_lead_days TYPE i VALUE 3.

    "! Contrôle tous les postes avant toute création (RG-16) :
    "! renvoie la liste complète des erreurs, vide si le message est valide
    METHODS check_items
      IMPORTING it_items         TYPE tt_items
                iv_today         TYPE d DEFAULT sy-datum
      RETURNING VALUE(rt_errors) TYPE tt_errors.

    "! RG-12 : date confirmée = max(date souhaitée, aujourd'hui + délai minimal)
    METHODS confirmed_date
      IMPORTING iv_requested   TYPE d
                iv_today       TYPE d DEFAULT sy-datum
      RETURNING VALUE(rv_date) TYPE d.
ENDCLASS.


CLASS zcl_edi_orders_rules IMPLEMENTATION.

  METHOD check_items.
    LOOP AT it_items INTO DATA(ls_item).

      " RG-06 : quantité strictement positive
      IF ls_item-menge <= 0.
        APPEND VALUE #( posex = ls_item-posex
                        code  = 'ERR-QTY-001'
                        text  = |Poste { ls_item-posex } : quantité invalide| )
               TO rt_errors.
      ENDIF.

      " RG-07 : date souhaitée obligatoire / RG-08 : pas dans le passé
      IF ls_item-req_date IS INITIAL.
        APPEND VALUE #( posex = ls_item-posex
                        code  = 'ERR-DAT-001'
                        text  = |Poste { ls_item-posex } : date de livraison absente| )
               TO rt_errors.
      ELSEIF ls_item-req_date < iv_today.
        APPEND VALUE #( posex = ls_item-posex
                        code  = 'ERR-DAT-002'
                        text  = |Poste { ls_item-posex } : date de livraison dans le passé| )
               TO rt_errors.
      ENDIF.

    ENDLOOP.
  ENDMETHOD.


  METHOD confirmed_date.
    DATA(lv_earliest) = CONV d( iv_today + c_min_lead_days ).
    rv_date = COND #( WHEN iv_requested > lv_earliest THEN iv_requested
                      ELSE lv_earliest ).
  ENDMETHOD.

ENDCLASS.


*"* ------------------------------------------------------------------
*"* Classe de test ABAP Unit (dans SAP : include « Test Classes » de la classe)
*"* Mêmes cas que les tests Python T6, T7 et RG-12
*"* ------------------------------------------------------------------
CLASS ltc_orders_rules DEFINITION FINAL
  FOR TESTING DURATION SHORT RISK LEVEL HARMLESS.

  PRIVATE SECTION.
    CONSTANTS c_today TYPE d VALUE '20261219'.
    DATA mo_cut TYPE REF TO zcl_edi_orders_rules.

    METHODS setup.
    METHODS valid_item_has_no_error   FOR TESTING.
    METHODS zero_quantity_is_rejected FOR TESTING.
    METHODS missing_date_is_rejected  FOR TESTING.
    METHODS past_date_is_rejected     FOR TESTING.
    METHODS all_errors_are_collected  FOR TESTING.
    METHODS early_date_is_shifted     FOR TESTING.
    METHODS later_date_is_kept        FOR TESTING.
ENDCLASS.


CLASS ltc_orders_rules IMPLEMENTATION.

  METHOD setup.
    mo_cut = NEW #( ).
  ENDMETHOD.

  METHOD valid_item_has_no_error.
    DATA(lt_errors) = mo_cut->check_items(
      it_items = VALUE #( ( posex = '000010' cust_matnr = 'MEC-RLT-6205'
                            menge = 100 req_date = '20270115' ) )
      iv_today = c_today ).
    cl_abap_unit_assert=>assert_initial( lt_errors ).
  ENDMETHOD.

  METHOD zero_quantity_is_rejected.      " équivalent du test Python T6
    DATA(lt_errors) = mo_cut->check_items(
      it_items = VALUE #( ( posex = '000010' cust_matnr = 'MEC-RLT-6205'
                            menge = 0 req_date = '20270115' ) )
      iv_today = c_today ).
    cl_abap_unit_assert=>assert_equals( act = lines( lt_errors ) exp = 1 ).
    cl_abap_unit_assert=>assert_equals( act = lt_errors[ 1 ]-code exp = 'ERR-QTY-001' ).
  ENDMETHOD.

  METHOD missing_date_is_rejected.       " équivalent du test Python T7
    DATA(lt_errors) = mo_cut->check_items(
      it_items = VALUE #( ( posex = '000010' cust_matnr = 'MEC-RLT-6205'
                            menge = 10 ) )
      iv_today = c_today ).
    cl_abap_unit_assert=>assert_equals( act = lt_errors[ 1 ]-code exp = 'ERR-DAT-001' ).
  ENDMETHOD.

  METHOD past_date_is_rejected.
    DATA(lt_errors) = mo_cut->check_items(
      it_items = VALUE #( ( posex = '000010' cust_matnr = 'MEC-RLT-6205'
                            menge = 10 req_date = '20261201' ) )
      iv_today = c_today ).
    cl_abap_unit_assert=>assert_equals( act = lt_errors[ 1 ]-code exp = 'ERR-DAT-002' ).
  ENDMETHOD.

  METHOD all_errors_are_collected.       " RG-16 : contrôle complet du message
    DATA(lt_errors) = mo_cut->check_items(
      it_items = VALUE #( ( posex = '000010' cust_matnr = 'MEC-RLT-6205' menge = 0 )
                          ( posex = '000020' cust_matnr = 'MEC-VRN-D50'  menge = 5
                            req_date = '20261201' ) )
      iv_today = c_today ).
    cl_abap_unit_assert=>assert_equals( act = lines( lt_errors ) exp = 3 ).
  ENDMETHOD.

  METHOD early_date_is_shifted.          " RG-12 : 20/12 demandé, 19/12 + 3 j = 22/12
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->confirmed_date( iv_requested = '20261220' iv_today = c_today )
      exp = CONV d( '20261222' ) ).
  ENDMETHOD.

  METHOD later_date_is_kept.             " RG-12 : 15/01 demandé, conservé
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->confirmed_date( iv_requested = '20270115' iv_today = c_today )
      exp = CONV d( '20270115' ) ).
  ENDMETHOD.

ENDCLASS.
