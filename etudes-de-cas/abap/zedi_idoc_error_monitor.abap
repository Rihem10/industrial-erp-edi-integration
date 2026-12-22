*&---------------------------------------------------------------------*
*& Report ZEDI_IDOC_ERROR_MONITOR
*&---------------------------------------------------------------------*
*& Liste des IDocs ORDERS / ORDRSP en erreur, avec le dernier message
*& d'erreur et l'action conseillée (voir le runbook, étude de cas 2).
*&
*& ÉTUDE DE CAS - code illustratif écrit pour un portfolio.
*& Il n'a été ni compilé ni exécuté dans un système SAP.
*&---------------------------------------------------------------------*
REPORT zedi_idoc_error_monitor.

TABLES edidc.

SELECT-OPTIONS: s_credat FOR edidc-credat DEFAULT sy-datum,
                s_mestyp FOR edidc-mestyp,
                s_status FOR edidc-status.

TYPES: BEGIN OF ty_line,
         docnum  TYPE edidc-docnum,
         direct  TYPE edidc-direct,
         mestyp  TYPE edidc-mestyp,
         sndprn  TYPE edidc-sndprn,
         rcvprn  TYPE edidc-rcvprn,
         status  TYPE edidc-status,
         credat  TYPE edidc-credat,
         cretim  TYPE edidc-cretim,
         message TYPE string,
         action  TYPE string,
       END OF ty_line,
       tt_line TYPE STANDARD TABLE OF ty_line WITH EMPTY KEY.

INITIALIZATION.
  " Valeurs proposées : les deux messages du flux et les statuts d'erreur
  s_mestyp[] = VALUE #( sign = 'I' option = 'EQ'
                        ( low = 'ORDERS' )
                        ( low = 'ORDRSP' ) ).
  s_status[] = VALUE #( sign = 'I' option = 'EQ'
                        ( low = '02' ) ( low = '26' ) ( low = '29' )
                        ( low = '51' ) ( low = '56' ) ).

START-OF-SELECTION.

  " 1. En-têtes des IDocs (enregistrements de contrôle)
  SELECT docnum, direct, mestyp, sndprn, rcvprn, status, credat, cretim
    FROM edidc
    WHERE credat IN @s_credat
      AND mestyp IN @s_mestyp
      AND status IN @s_status
    ORDER BY credat DESCENDING, cretim DESCENDING
    INTO TABLE @DATA(lt_idocs)
    UP TO 1000 ROWS.

  IF lt_idocs IS INITIAL.
    MESSAGE 'Aucun IDoc en erreur pour cette sélection' TYPE 'S'.
    RETURN.
  ENDIF.

  " 2. Historique des statuts : on ne garde que le dernier par IDoc
  SELECT docnum, countr, statxt, stamid, stamno, stapa1, stapa2, stapa3, stapa4
    FROM edids
    FOR ALL ENTRIES IN @lt_idocs
    WHERE docnum = @lt_idocs-docnum
    INTO TABLE @DATA(lt_status).

  SORT lt_status BY docnum ASCENDING countr DESCENDING.
  DELETE ADJACENT DUPLICATES FROM lt_status COMPARING docnum.

  " 3. Construction de la liste avec le message lisible et l'action conseillée
  DATA lt_out TYPE tt_line.

  LOOP AT lt_idocs INTO DATA(ls_idoc).
    DATA(ls_out) = CORRESPONDING ty_line( ls_idoc ).

    READ TABLE lt_status INTO DATA(ls_status)
         WITH KEY docnum = ls_idoc-docnum BINARY SEARCH.
    IF sy-subrc = 0.
      IF ls_status-stamid IS NOT INITIAL.
        MESSAGE ID ls_status-stamid TYPE 'I' NUMBER ls_status-stamno
                WITH ls_status-stapa1 ls_status-stapa2
                     ls_status-stapa3 ls_status-stapa4
                INTO ls_out-message.
      ELSE.
        ls_out-message = ls_status-statxt.
      ENDIF.
    ENDIF.

    ls_out-action = SWITCH #( ls_idoc-status
      WHEN '02' THEN `Tester la destination RFC (SM59), puis retraiter (BD87)`
      WHEN '26' THEN `Contrôler la structure de l'IDoc (WE02, WE60)`
      WHEN '29' THEN `Contrôler le profil partenaire sortant (WE20)`
      WHEN '56' THEN `Créer ou corriger le profil partenaire entrant (WE20), puis BD87`
      WHEN '51' THEN `Corriger la donnée de base (VD51, VOE2, VOE4...), puis BD87`
      ELSE           `Analyser l'IDoc (WE02)` ).

    APPEND ls_out TO lt_out.
    CLEAR ls_status.
  ENDLOOP.

  " 4. Affichage ALV
  TRY.
      cl_salv_table=>factory( IMPORTING r_salv_table = DATA(lo_alv)
                              CHANGING  t_table      = lt_out ).
      lo_alv->get_functions( )->set_all( abap_true ).
      lo_alv->get_columns( )->set_optimize( abap_true ).
      lo_alv->display( ).
    CATCH cx_salv_msg INTO DATA(lx_salv).
      MESSAGE lx_salv TYPE 'E'.
  ENDTRY.
