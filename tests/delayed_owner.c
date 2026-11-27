/* X11 PRIMARY owner which holds a UTF8_STRING reply until stdin is readable. */
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <errno.h>
#include <unistd.h>

static int ignore_x_error (Display *display, XErrorEvent *event)
{
  return 0;
}

int main (void)
{
  Display *d = XOpenDisplay (NULL);
  Window w;
  Atom utf8, targets, property;
  XSelectionRequestEvent request;
  int pending = 0;
  if (!d) return 1;
  XSetErrorHandler (ignore_x_error);
  w = XCreateSimpleWindow (d, DefaultRootWindow (d), 0, 0, 1, 1, 0, 0, 0);
  utf8 = XInternAtom (d, "UTF8_STRING", False);
  targets = XInternAtom (d, "TARGETS", False);
  XSetSelectionOwner (d, XA_PRIMARY, w, CurrentTime);
  XFlush (d);
  puts ("READY"); fflush (stdout);
  for (;;)
    {
      fd_set fds;
      FD_ZERO (&fds); FD_SET (ConnectionNumber (d), &fds); FD_SET (STDIN_FILENO, &fds);
      if (!XPending (d) && select (ConnectionNumber (d) + 1, &fds, NULL, NULL, NULL) < 0) break;
      if (FD_ISSET (STDIN_FILENO, &fds))
        {
          char buf[8];
          if (read (STDIN_FILENO, buf, sizeof buf) <= 0) break;
          if (pending)
            {
              XEvent reply = {0};
              const char *text = "delayed_secret";
              property = request.property == None ? request.target : request.property;
              XChangeProperty (d, request.requestor, property, request.target, 8, PropModeReplace,
                               (const unsigned char *) text, strlen (text));
              reply.xselection.type = SelectionNotify;
              reply.xselection.display = d;
              reply.xselection.requestor = request.requestor;
              reply.xselection.selection = request.selection;
              reply.xselection.target = request.target;
              reply.xselection.property = property;
              reply.xselection.time = request.time;
              XSendEvent (d, request.requestor, False, 0, &reply);
              XFlush (d);
              XSync (d, False);
              puts ("REPLIED"); fflush (stdout);
              pending = 0;
            }
        }
      while (XPending (d))
        {
          XEvent event;
          XNextEvent (d, &event);
          if (event.type != SelectionRequest) continue;
          request = event.xselectionrequest;
          if (request.target == utf8 || request.target == XA_STRING)
            {
              pending = 1;
              puts ("PENDING"); fflush (stdout);
            }
          else
            {
              XEvent reply = {0};
              property = request.property == None ? request.target : request.property;
              if (request.target == targets)
                {
                  Atom values[] = { targets, utf8, XA_STRING };
                  XChangeProperty (d, request.requestor, property, XA_ATOM, 32, PropModeReplace,
                                   (unsigned char *) values, 3);
                }
              else property = None;
              reply.xselection.type = SelectionNotify;
              reply.xselection.display = d;
              reply.xselection.requestor = request.requestor;
              reply.xselection.selection = request.selection;
              reply.xselection.target = request.target;
              reply.xselection.property = property;
              reply.xselection.time = request.time;
              XSendEvent (d, request.requestor, False, 0, &reply);
              XFlush (d);
            }
        }
    }
  XCloseDisplay (d);
  return 0;
}
