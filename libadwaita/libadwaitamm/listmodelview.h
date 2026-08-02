/* Copyright (c) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * This file is part of libadwaitamm.
 *
 * libadwaitamm is free software: you can redistribute it and/or modify it
 * under the terms of the GNU Lesser General Public License as published
 * by the Free Software Foundation, either version 2.1 of the License,
 * or (at your option) any later version.
 *
 * libadwaitamm is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this library.  If not, see <http://www.gnu.org/licenses/>.
 */

#ifndef _LIBADWAITAMM_LISTMODELVIEW_H
#define _LIBADWAITAMM_LISTMODELVIEW_H

#include <cstddef>
#include <iterator>
#include <type_traits>

#include <giomm/listmodel.h>
#include <glibmm/refptr.h>
#include <glibmm/wrap.h>
#include <gtkmm/widget.h>

namespace Adw {
/** A typed, non-owning view of the items in a Gio::ListModel.
 *
 * Several libadwaita getters hand back a `GListModel` whose items are all of one type: the open
 * dialogs of a window, the pages of a navigation view. This view gives them a type-safe,
 * container-like interface without copying the model into a std::vector: items are wrapped on
 * access, and the view itself only holds a reference to the model.
 *
 * Because the items are produced on demand, the view reflects later changes to the model, and an
 * index is only valid for as long as the model is unchanged.
 *
 * @newin{1,9}
 */
template<typename T>
class ListModelView {
public:
  /**
   * Widgets are owned by their parent and handed out as plain pointers; everything else is
   * reference-counted.
   */
  static constexpr bool holds_pointer = std::is_base_of_v<Gtk::Widget, T>;

  using value_type = std::conditional_t<holds_pointer, T*, Glib::RefPtr<T>>;
  using size_type = std::size_t;

  ListModelView() = default;

  explicit ListModelView(const Glib::RefPtr<Gio::ListModel>& model) : model_(model) {}

  /** The number of items currently in the model. */
  size_type size() const {
    return model_ ? g_list_model_get_n_items(const_cast<GListModel*>(model_->gobj())) : 0;
  }

  bool empty() const {
    return size() == 0;
  }

  /** The item at @a position, or an empty value if there is none. */
  value_type operator[](size_type position) const {
    if (!model_) {
      return value_type();
    }
    GObject* object = g_list_model_get_object(const_cast<GListModel*>(model_->gobj()),
                                              static_cast<guint>(position));
    if (!object) {
      return value_type();
    }
    // Glib::wrap_auto() rather than the per-type Glib::wrap() overloads: the
    // latter are declared in each type's own header, which this one cannot
    // include without a cycle, and a qualified call in a template resolves
    // its overload set at definition time.
    if constexpr (holds_pointer) {
      // A widget wrapper does not own a reference -- the C instance owns the
      // wrapper -- so the one g_list_model_get_object() gave us has to go back.
      T* wrapper = dynamic_cast<T*>(Glib::wrap_auto(object, false));
      g_object_unref(object);
      return wrapper;
    } else {
      // Here the wrapper takes the reference over.
      return Glib::make_refptr_for_instance<T>(dynamic_cast<T*>(Glib::wrap_auto(object, false)));
    }
  }

  value_type at(size_type position) const {
    return (*this)[position];
  }

  class iterator {
  public:
    using iterator_category = std::random_access_iterator_tag;
    using value_type = ListModelView::value_type;
    using difference_type = std::ptrdiff_t;
    using pointer = void;
    using reference = value_type;

    iterator() = default;
    iterator(const ListModelView* view, size_type position) : view_(view), position_(position) {}

    reference operator*() const {
      return (*view_)[position_];
    }
    reference operator[](difference_type n) const {
      return (*view_)[position_ + n];
    }

    iterator& operator++() {
      ++position_;
      return *this;
    }
    iterator operator++(int) {
      auto copy = *this;
      ++position_;
      return copy;
    }
    iterator& operator--() {
      --position_;
      return *this;
    }
    iterator operator--(int) {
      auto copy = *this;
      --position_;
      return copy;
    }
    iterator& operator+=(difference_type n) {
      position_ += n;
      return *this;
    }
    iterator& operator-=(difference_type n) {
      position_ -= n;
      return *this;
    }

    friend iterator operator+(iterator it, difference_type n) {
      return it += n;
    }
    friend iterator operator+(difference_type n, iterator it) {
      return it += n;
    }
    friend iterator operator-(iterator it, difference_type n) {
      return it -= n;
    }
    friend difference_type operator-(const iterator& a, const iterator& b) {
      return static_cast<difference_type>(a.position_) - static_cast<difference_type>(b.position_);
    }

    friend bool operator==(const iterator& a, const iterator& b) {
      return a.position_ == b.position_;
    }
    friend bool operator!=(const iterator& a, const iterator& b) {
      return !(a == b);
    }
    friend bool operator<(const iterator& a, const iterator& b) {
      return a.position_ < b.position_;
    }
    friend bool operator>(const iterator& a, const iterator& b) {
      return b < a;
    }
    friend bool operator<=(const iterator& a, const iterator& b) {
      return !(b < a);
    }
    friend bool operator>=(const iterator& a, const iterator& b) {
      return !(a < b);
    }

  private:
    const ListModelView* view_ = nullptr;
    size_type position_ = 0;
  };

  using const_iterator = iterator;

  iterator begin() const {
    return iterator(this, 0);
  }
  iterator end() const {
    return iterator(this, size());
  }

  /** The underlying model, for the operations this view does not cover. */
  const Glib::RefPtr<Gio::ListModel>& model() const {
    return model_;
  }

  explicit operator bool() const {
    return static_cast<bool>(model_);
  }

private:
  Glib::RefPtr<Gio::ListModel> model_;
};

} // namespace Adw

#endif /* _LIBADWAITAMM_LISTMODELVIEW_H */
