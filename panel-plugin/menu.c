/* Searchable live clipboard picker. */
#ifdef HAVE_CONFIG_H
#include <config.h>
#endif
#include <gtk/gtk.h>
#include <libxfce4ui/libxfce4ui.h>
#include "common.h"
#include "collector.h"
#include "history.h"
#include "menu.h"

struct _ClipmanMenuPrivate
{
  ClipmanHistory *history;
  GtkWidget *entry, *list, *empty, *scroll, *dialog;
  gboolean reverse, never_confirm;
  gboolean confirming;
  guint paste, max_items;
#ifdef HAVE_QRENCODE
  gboolean qr;
#endif
};

G_DEFINE_TYPE_WITH_PRIVATE (ClipmanMenu, clipman_menu, GTK_TYPE_WINDOW)
enum { PROP_0, REVERSE_ORDER, PASTE_ON_ACTIVATE, NEVER_CONFIRM_HISTORY_CLEAR, MAX_MENU_ITEMS,
#ifdef HAVE_QRENCODE
       SHOW_QR_CODE,
#endif
};

typedef struct
{
  ClipmanHistoryType type;
  gchar *text;
  GdkPixbuf *image;
} PickerItem;

static void
picker_item_free (gpointer data)
{
  PickerItem *item = data;
  g_free (item->text);
  g_clear_object (&item->image);
  g_free (item);
}

static void
select_row (ClipmanMenu *menu, GtkListBoxRow *row)
{
  PickerItem *item;
  GSList *items, *l;
  const ClipmanHistoryItem *live = NULL;
  gchar *text = NULL;
  GdkPixbuf *image = NULL;
  guint paste = menu->priv->paste;
  GtkClipboard *clipboard;
  ClipmanCollector *collector;
  if (row == NULL)
    return;
  item = g_object_get_data (G_OBJECT (row), "item");
  if (item == NULL)
    return;
  items = clipman_history_get_list (menu->priv->history);
  for (l = items; l != NULL; l = l->next)
    {
      const ClipmanHistoryItem *candidate = l->data;
      if (candidate->type == item->type &&
          (item->type == CLIPMAN_HISTORY_TYPE_TEXT ?
           g_strcmp0 (candidate->content.text, item->text) == 0 :
           candidate->content.image == item->image))
        { live = candidate; break; }
    }
  if (live != NULL && item->type == CLIPMAN_HISTORY_TYPE_TEXT)
    text = g_strdup (item->text);
  else if (live != NULL)
    {
      image = g_object_ref (item->image);
      clipman_history_set_image_to_restore (menu->priv->history, live);
    }
  g_slist_free (items);
  if (live == NULL)
    { gtk_widget_hide (GTK_WIDGET (menu)); return; }
  clipboard = gtk_clipboard_get (GDK_SELECTION_CLIPBOARD);
  gtk_widget_hide (GTK_WIDGET (menu));
  if (text != NULL)
    {
      gtk_clipboard_set_text (clipboard, text, -1);
      g_free (text);
    }
  else
    {
      collector = clipman_collector_get ();
      clipman_collector_set_is_restoring (collector, clipboard);
      g_object_unref (collector);
      gtk_clipboard_set_image (clipboard, image);
      g_object_unref (image);
    }
  clipman_common_paste_on_activate (paste);
}

static void
row_activated (GtkListBox *box, GtkListBoxRow *row, ClipmanMenu *menu)
{
  select_row (menu, row);
}

static gboolean
filter_row (GtkListBoxRow *row, gpointer data)
{
  ClipmanMenu *menu = data;
  PickerItem *item = g_object_get_data (G_OBJECT (row), "item");
  gchar *query, *value;
  gboolean result;
  query = g_utf8_casefold (gtk_entry_get_text (GTK_ENTRY (menu->priv->entry)), -1);
  value = g_utf8_casefold (item->type == CLIPMAN_HISTORY_TYPE_TEXT ? item->text : _("Image"), -1);
  result = strstr (value, query) != NULL;
  g_free (query);
  g_free (value);
  return result;
}

static void
search_changed (GtkEditable *entry, ClipmanMenu *menu)
{
  gtk_list_box_invalidate_filter (GTK_LIST_BOX (menu->priv->list));
  gtk_list_box_unselect_all (GTK_LIST_BOX (menu->priv->list));
}

static gboolean
key_press (GtkWidget *widget, GdkEventKey *event, ClipmanMenu *menu)
{
  GtkListBox *box = GTK_LIST_BOX (menu->priv->list);
  GtkListBoxRow *row = gtk_list_box_get_selected_row (box);
  GList *children, *l;
  if (event->keyval == GDK_KEY_Escape)
    { gtk_widget_hide (GTK_WIDGET (menu)); return TRUE; }
  if (event->keyval == GDK_KEY_Return || event->keyval == GDK_KEY_KP_Enter)
    {
      if (row == NULL)
        {
          children = gtk_container_get_children (GTK_CONTAINER (box));
          for (l = children; l != NULL; l = l->next)
            if (gtk_widget_get_child_visible (l->data)) { row = l->data; break; }
          g_list_free (children);
        }
      select_row (menu, row);
      return TRUE;
    }
  if (event->keyval == GDK_KEY_Down || event->keyval == GDK_KEY_Up)
    {
      GtkListBoxRow *candidate = NULL;
      children = gtk_container_get_children (GTK_CONTAINER (box));
      if (event->keyval == GDK_KEY_Up) children = g_list_reverse (children);
      for (l = children; l != NULL; l = l->next)
        {
          if (!gtk_widget_get_child_visible (l->data)) continue;
          if (row == NULL || candidate == row) { candidate = l->data; break; }
          if (l->data == row) candidate = row;
        }
      if (candidate != NULL)
        {
          GtkAdjustment *adj = gtk_scrolled_window_get_vadjustment (GTK_SCROLLED_WINDOW (menu->priv->scroll));
          GtkAllocation allocation;
          gdouble value = gtk_adjustment_get_value (adj), page = gtk_adjustment_get_page_size (adj);
          gtk_list_box_select_row (box, candidate);
          gtk_widget_get_allocation (GTK_WIDGET (candidate), &allocation);
          if (allocation.y < value) gtk_adjustment_set_value (adj, allocation.y);
          else if (allocation.y + allocation.height > value + page)
            gtk_adjustment_set_value (adj, allocation.y + allocation.height - page);
        }
      g_list_free (children);
      return TRUE;
    }
  return FALSE;
}

static gboolean
focus_out (GtkWidget *widget, GdkEventFocus *event, gpointer data)
{
  if (!CLIPMAN_MENU (widget)->priv->confirming)
    gtk_widget_hide (widget);
  return FALSE;
}

static void
clear_confirmed (GtkDialog *dialog, gint response, ClipmanMenu *menu)
{
  menu->priv->dialog = NULL;
  menu->priv->confirming = FALSE;
  if (dialog != NULL) gtk_widget_destroy (GTK_WIDGET (dialog));
  if (response == GTK_RESPONSE_YES)
    {
      ClipmanCollector *collector = clipman_collector_get ();
      GtkClipboard *clipboard;
      clipman_collector_clear_cache (collector);
      clipman_history_clear (menu->priv->history);
      g_object_unref (collector);
      clipboard = gtk_clipboard_get (GDK_SELECTION_CLIPBOARD);
      gtk_clipboard_set_text (clipboard, "", -1);
      gtk_clipboard_clear (clipboard);
      clipboard = gtk_clipboard_get (GDK_SELECTION_PRIMARY);
      gtk_clipboard_set_text (clipboard, "", -1);
      gtk_clipboard_clear (clipboard);
    }
}

static void
clear_history (GtkButton *button, ClipmanMenu *menu)
{
  GtkWidget *dialog;
  if (menu->priv->never_confirm)
    { clear_confirmed (NULL, GTK_RESPONSE_YES, menu); return; }
  if (menu->priv->dialog != NULL) return;
  dialog = gtk_message_dialog_new (GTK_WINDOW (menu), GTK_DIALOG_MODAL | GTK_DIALOG_DESTROY_WITH_PARENT,
                                   GTK_MESSAGE_QUESTION, GTK_BUTTONS_YES_NO,
                                   _("Are you sure you want to clear the history?"));
  menu->priv->dialog = dialog;
  menu->priv->confirming = TRUE;
  g_signal_connect_object (dialog, "response", G_CALLBACK (clear_confirmed), menu, 0);
  gtk_widget_show (dialog);
}

static void
clear_rows (ClipmanMenu *menu)
{
  GList *children = gtk_container_get_children (GTK_CONTAINER (menu->priv->list)), *l;
  for (l = children; l != NULL; l = l->next)
    gtk_widget_destroy (l->data);
  g_list_free (children);
}

static void
picker_hidden (GtkWidget *widget, ClipmanMenu *menu)
{
  clear_rows (menu);
}

static void
history_changed (ClipmanMenu *menu)
{
  /* Row data is independent of history and selection validates against it. */
  if (menu->priv->dialog != NULL)
    {
      GtkWidget *dialog = menu->priv->dialog;
      menu->priv->dialog = NULL;
      menu->priv->confirming = FALSE;
      gtk_widget_destroy (dialog);
    }
  gtk_widget_hide (GTK_WIDGET (menu));
  clear_rows (menu);
}

static void
populate (ClipmanMenu *menu)
{
  GSList *items, *l;
  clear_rows (menu);
  items = clipman_history_get_list (menu->priv->history);
  if (menu->priv->reverse) items = g_slist_reverse (items);
  for (l = items; l != NULL; l = l->next)
    {
      ClipmanHistoryItem *item = l->data;
      PickerItem *copy = g_new0 (PickerItem, 1);
      GtkWidget *row = gtk_list_box_row_new (), *content;
      copy->type = item->type;
      if (item->type == CLIPMAN_HISTORY_TYPE_TEXT)
        {
          content = gtk_label_new (item->preview.text);
          copy->text = g_strdup (item->content.text);
          gtk_label_set_xalign (GTK_LABEL (content), 0);
          gtk_label_set_ellipsize (GTK_LABEL (content), PANGO_ELLIPSIZE_END);
        }
      else
        {
          content = gtk_box_new (GTK_ORIENTATION_HORIZONTAL, 8);
          copy->image = g_object_ref (item->content.image);
          gtk_box_pack_start (GTK_BOX (content), gtk_image_new_from_pixbuf (item->preview.image), FALSE, FALSE, 0);
          gtk_box_pack_start (GTK_BOX (content), gtk_label_new (_("Image")), FALSE, FALSE, 0);
        }
      g_object_set_data_full (G_OBJECT (row), "item", copy, picker_item_free);
      gtk_container_add (GTK_CONTAINER (row), content);
      gtk_container_add (GTK_CONTAINER (menu->priv->list), row);
    }
  g_slist_free (items);
  gtk_widget_show_all (menu->priv->list);
  gtk_entry_set_text (GTK_ENTRY (menu->priv->entry), "");
  gtk_list_box_invalidate_filter (GTK_LIST_BOX (menu->priv->list));
}

void
clipman_menu_popup (GtkWidget *widget)
{
  ClipmanMenu *menu = CLIPMAN_MENU (widget);
  GdkDisplay *display = gdk_display_get_default ();
  GdkDevice *pointer = gdk_seat_get_pointer (gdk_display_get_default_seat (display));
  GdkMonitor *monitor = gdk_display_get_monitor_at_point (display, 0, 0);
  GdkRectangle area;
  gint x, y, width, height, min_width, min_height;
  gdk_device_get_position (pointer, NULL, &x, &y);
  monitor = gdk_display_get_monitor_at_point (display, x, y);
  gdk_monitor_get_workarea (monitor, &area);
  populate (menu);
  gtk_widget_get_preferred_width (widget, &min_width, NULL);
  gtk_widget_get_preferred_height (widget, &min_height, NULL);
  width = MIN (area.width, MAX (420, min_width));
  height = MIN (area.height, MAX (420, min_height));
  {
    GdkGeometry geometry = { 0 };
    geometry.max_width = area.width;
    geometry.max_height = area.height;
    gtk_window_set_geometry_hints (GTK_WINDOW (widget), NULL, &geometry, GDK_HINT_MAX_SIZE);
  }
  gtk_window_resize (GTK_WINDOW (widget), width, height);
  gtk_window_move (GTK_WINDOW (widget), CLAMP (x, area.x, MAX (area.x, area.x + area.width - width)),
                   CLAMP (y, area.y, MAX (area.y, area.y + area.height - height)));
  gtk_widget_show (widget);
  gtk_window_present (GTK_WINDOW (widget));
  gtk_widget_grab_focus (menu->priv->entry);
}

static void
set_property (GObject *object, guint id, const GValue *value, GParamSpec *pspec)
{
  ClipmanMenuPrivate *p = CLIPMAN_MENU (object)->priv;
  switch (id) {
    case REVERSE_ORDER: p->reverse = g_value_get_boolean (value); break;
    case PASTE_ON_ACTIVATE: p->paste = g_value_get_uint (value); break;
    case NEVER_CONFIRM_HISTORY_CLEAR: p->never_confirm = g_value_get_boolean (value); break;
    case MAX_MENU_ITEMS: p->max_items = g_value_get_uint (value); break;
#ifdef HAVE_QRENCODE
    case SHOW_QR_CODE: p->qr = g_value_get_boolean (value); break;
#endif
    default: G_OBJECT_WARN_INVALID_PROPERTY_ID (object, id, pspec);
  }
}
static void
get_property (GObject *object, guint id, GValue *value, GParamSpec *pspec)
{
  ClipmanMenuPrivate *p = CLIPMAN_MENU (object)->priv;
  switch (id) {
    case REVERSE_ORDER: g_value_set_boolean (value, p->reverse); break;
    case PASTE_ON_ACTIVATE: g_value_set_uint (value, p->paste); break;
    case NEVER_CONFIRM_HISTORY_CLEAR: g_value_set_boolean (value, p->never_confirm); break;
    case MAX_MENU_ITEMS: g_value_set_uint (value, p->max_items); break;
#ifdef HAVE_QRENCODE
    case SHOW_QR_CODE: g_value_set_boolean (value, p->qr); break;
#endif
    default: G_OBJECT_WARN_INVALID_PROPERTY_ID (object, id, pspec);
  }
}
static void
finalize (GObject *object)
{
  g_object_unref (CLIPMAN_MENU (object)->priv->history);
  G_OBJECT_CLASS (clipman_menu_parent_class)->finalize (object);
}
static void
clipman_menu_class_init (ClipmanMenuClass *klass)
{
  GObjectClass *object = G_OBJECT_CLASS (klass);
  object->set_property = set_property; object->get_property = get_property; object->finalize = finalize;
  g_object_class_install_property (object, REVERSE_ORDER, g_param_spec_boolean ("reverse-order", "Reverse", "Reverse history", FALSE, G_PARAM_READWRITE));
  g_object_class_install_property (object, PASTE_ON_ACTIVATE, g_param_spec_uint ("paste-on-activate", "Paste", "Paste on activation", 0, 2, 0, G_PARAM_READWRITE));
  g_object_class_install_property (object, NEVER_CONFIRM_HISTORY_CLEAR, g_param_spec_boolean ("never-confirm-history-clear", "Confirm", "Clear confirmation", FALSE, G_PARAM_READWRITE));
  g_object_class_install_property (object, MAX_MENU_ITEMS, g_param_spec_uint ("max-menu-items", "Maximum", "Legacy menu limit", 1, 100, 15, G_PARAM_READWRITE));
#ifdef HAVE_QRENCODE
  g_object_class_install_property (object, SHOW_QR_CODE, g_param_spec_boolean ("show-qr-code", "QR", "Legacy QR setting", FALSE, G_PARAM_READWRITE));
#endif
}
static void
clipman_menu_init (ClipmanMenu *menu)
{
  GtkWidget *box, *scroll, *button;
  menu->priv = clipman_menu_get_instance_private (menu);
  menu->priv->history = clipman_history_get ();
  clipman_history_set_scale_factor (menu->priv->history, NULL, GTK_WIDGET (menu));
  g_signal_connect_object (menu->priv->history, "item-added", G_CALLBACK (history_changed), menu, G_CONNECT_SWAPPED);
  g_signal_connect_object (menu->priv->history, "clear", G_CALLBACK (history_changed), menu, G_CONNECT_SWAPPED);
  gtk_window_set_title (GTK_WINDOW (menu), _("Clipboard history"));
  gtk_window_set_default_size (GTK_WINDOW (menu), 420, 420);
  gtk_window_set_decorated (GTK_WINDOW (menu), FALSE);
  gtk_window_set_accept_focus (GTK_WINDOW (menu), TRUE);
  gtk_window_set_skip_taskbar_hint (GTK_WINDOW (menu), TRUE);
  gtk_window_set_type_hint (GTK_WINDOW (menu), GDK_WINDOW_TYPE_HINT_UTILITY);
  box = gtk_box_new (GTK_ORIENTATION_VERTICAL, 6);
  gtk_container_set_border_width (GTK_CONTAINER (box), 6);
  gtk_container_add (GTK_CONTAINER (menu), box);
  menu->priv->entry = gtk_search_entry_new ();
  gtk_entry_set_placeholder_text (GTK_ENTRY (menu->priv->entry), _("Search history"));
  gtk_box_pack_start (GTK_BOX (box), menu->priv->entry, FALSE, FALSE, 0);
  scroll = gtk_scrolled_window_new (NULL, NULL);
  menu->priv->scroll = scroll;
  gtk_box_pack_start (GTK_BOX (box), scroll, TRUE, TRUE, 0);
  menu->priv->list = gtk_list_box_new ();
  menu->priv->empty = gtk_label_new (_("No matching history items"));
  gtk_widget_show (menu->priv->empty);
  gtk_list_box_set_placeholder (GTK_LIST_BOX (menu->priv->list), menu->priv->empty);
  gtk_list_box_set_filter_func (GTK_LIST_BOX (menu->priv->list), filter_row, menu, NULL);
  gtk_container_add (GTK_CONTAINER (scroll), menu->priv->list);
  button = gtk_button_new_with_label (_("Clear history"));
  gtk_box_pack_start (GTK_BOX (box), button, FALSE, FALSE, 0);
  g_signal_connect (button, "clicked", G_CALLBACK (clear_history), menu);
  g_signal_connect (menu->priv->entry, "changed", G_CALLBACK (search_changed), menu);
  g_signal_connect (menu->priv->list, "row-activated", G_CALLBACK (row_activated), menu);
  g_signal_connect (menu, "key-press-event", G_CALLBACK (key_press), menu);
  g_signal_connect (menu, "focus-out-event", G_CALLBACK (focus_out), NULL);
  g_signal_connect (menu, "hide", G_CALLBACK (picker_hidden), menu);
  g_signal_connect (menu, "delete-event", G_CALLBACK (gtk_widget_hide_on_delete), NULL);
  gtk_widget_show_all (box);
}
GtkWidget *clipman_menu_new (void) { return g_object_new (CLIPMAN_TYPE_MENU, NULL); }
