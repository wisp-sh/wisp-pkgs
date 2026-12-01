//! Derive a builder for a struct

#![crate_type = "proc-macro"]
#![deny(warnings)]

extern crate proc_macro;
extern crate derive_builder_core;

use proc_macro::TokenStream;

#[doc(hidden)]
#[proc_macro_derive(
    Builder,
    attributes(
        builder,
        builder_field_attr,
        builder_impl_attr,
        builder_setter_attr,
        builder_struct_attr
    )
)]
pub fn derive(input: TokenStream) -> TokenStream {
    // Syn 1 disables parse_macro_input on Wasm. Parse the proc-macro2 stream instead.
    let ast = match syn::parse2(input.into()) {
        Ok(ast) => ast,
        Err(error) => return error.into_compile_error().into(),
    };
    derive_builder_core::builder_for_struct(ast).into()
}
