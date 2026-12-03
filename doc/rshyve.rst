Experimental rshyve support
===========================

`rshyve <https://github.com/TritonDataCenter/rshyve>`_ is a Rust userspace VMM
for illumos bhyve. It can replace ``/usr/sbin/bhyve`` inside a bhyve zone when
the platform supports the ``try_bhyve_override`` feature and a valid
``/bhyve.zone`` file (or symlink) exists in the zone root.

This integration is experimental and disabled by default.

Requirements
------------

* A compute node running an illumos platform with ``try_bhyve_override``
  support (see the rshyve ``docs/platform.md``).
* A built rshyve binary on every compute node that should use it. The default
  path is ``/opt/rshyve/rshyve``. esdc copies it into each VM zone root, so the
  node must have enough space for one copy per bhyve VM.
* rshyve must be able to run the bhyve options configured by esdc. Review
  ``VMS_VM_BHYVE_EXTRA_OPTS``; rshyve does not support every bhyve option
  (for example ``-D``, ``-k`` and ``--json-config`` are refused).
* Use virtio or NVMe disks. rshyve refuses ``ahci-hd``, which is what vmadm
  creates for the esdc ``ahci`` disk model.
* rshyve exposes VNC only on a Unix socket (no TCP, no ``vga=on`` and no
  ``wait``). The platform bhyve zone brand must build the framebuffer with
  ``unix=``; a brand that passes ``tcp=`` will make rshyve refuse the VM.

Enabling
--------

Add the following to ``local_settings.py`` (or the deployment settings)::

    VMS_RSHYVE_ENABLED = True
    VMS_RSHYVE_BIN = '/opt/rshyve/rshyve'

With the switch enabled, esdc prepares the override for compatible bhyve VMs:

* when a VM is created (including recreate), after ``vmadm create`` and before
  ``vmadm start``;
* when a bhyve VM is started or rebooted.

The command copies the configured binary to
``/<zpool>/<uuid>/root/bhyve.zone`` (a symlink from inside the zone would point
into the zone root, not at the host's ``/opt``). It also creates the
``.esdc-rshyve`` marker next to it, but only if the binary is executable. If it
is missing, the VM starts normally with the platform bhyve and a warning is
written to the task log; an override previously installed by esdc is removed,
so enabling the switch on a node without rshyve is safe. VMs with an ``ahci``
disk or with ``-D``, ``-k`` or ``--json-config`` in their bhyve extra options
are left on the platform bhyve with a warning; they are never started with an
override that rshyve would refuse.

Disabling
---------

Set ``VMS_RSHYVE_ENABLED = False`` and restart the affected VMs. On the next
start esdc removes ``/bhyve.zone`` and the ``.esdc-rshyve`` marker only when the
marker is present, so files created manually by an operator are left untouched.
A running VM keeps using rshyve until it is restarted.

Limitations
-----------

* Only bhyve VMs are affected; KVM VMs and OS zones are unchanged.
* The switch is installation-wide, not per VM or per compute node. Use it only
  when all relevant bhyve nodes are prepared for rshyve.
* rshyve is experimental software. Roll back by disabling the switch, or by
  restarting a VM after removing its ``/bhyve.zone`` file.
* There is no GUI field for this setting; it is an operator-level setting like
  ``VMS_VM_BHYVE_EXTRA_OPTS``.
